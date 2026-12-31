# Discord-Meldungen

Was die Website in den Discord schickt, wohin, und was **nie** dorthin geht.
Einstellen unter Admin → Verbindungen → Discord. Seit Discord III (#566) schickt **der Bot**
alles – Webhook-Adressen gibt es nicht mehr.

## Die eine Regel

**Was nur Mitglieder oder der Vorstand sehen dürfen, geht nie in einen
öffentlichen Kanal – und ein privater Kanal fällt nie auf einen öffentlichen
zurück.** Internes geht auch nie in den Mitgliederkanal (#605). Das entscheidet
eine Stelle im Code (`discord_service.send_event` mit `allowed_in_target`),
egal welcher Schalter an ist. Discord ist ein fremder Dienst: Auch in den
privaten Vorstands-Kanal gehen keine Namen, Adressen oder Nachrichtentexte –
interne News und Events dort nur mit Titel, Zeit, Ort und Link.

Und die zweite, seit #566: **Bot aus = keine Meldung.** Ist der Bot aus oder
nicht verbunden, wird nichts gesendet – kein Rückfall auf einen anderen Weg.
Der Versand-Log hält es mit Grund fest („Der Bot ist aus …“), Betrieb & Logs
zeigt es.

## Kanäle (Ziele)

| Ziel | Was | Ohne eigenen Kanal |
| --- | --- | --- |
| **Community** | Standard für alles Öffentliche | – (ohne ihn geht nichts Öffentliches hinaus) |
| **News** | veröffentlichte News | geht an Community |
| **Events und Turniere** | angekündigte Events, Fast-Lap-Bestzeiten, Turnier-Meldungen – je Turnier eine im Kanal, alles Weitere im Thread darunter | geht an Community |
| **Mitglieder** (privat, #605) | News und Events nur für Mitglieder – der Kanal ist im Discord nur für die Rolle „Mitglied“ sichtbar | **es wird nichts gesendet** |
| **Vorstand** (privat) | neuer Mitgliedsantrag, neue Kontaktanfrage – nur der Hinweis; interne News und Events nur mit Titel, Zeit, Ort | **es wird nichts gesendet** |
| **Betrieb** (privat) | rote Auto-Checks, neue Serverfehler | **es wird nichts gesendet** |

Je Ziel wählt man einen Kanal aus der Liste des Servers – die Liste zeigt die
Textkanäle mit dem, was der Bot dort darf; Kanäle ohne „Nachrichten senden“
sind ausgegraut. Ist der Bot gerade nicht verbunden, lässt sich stattdessen
die Kanal-ID eintragen (Discord → Einstellungen → Erweitert → Entwicklermodus,
Rechtsklick auf den Kanal → „Kanal-ID kopieren“). Je Ziel gibt es „Test“; der
Test sagt dazu, wenn er mangels eigenem Kanal in der Community gelandet ist.

Der Bot braucht im gewählten Kanal **„Kanal ansehen“, „Nachrichten senden“ und
„Links einbetten“** (Kanal → Bearbeiten → Berechtigungen → Bot-Rolle). Fehlt
ein Recht, steht das beim Ziel und in der Tageszentrale mit genau diesem
Klickweg. Wo Turnier-Meldungen landen (Events und Turniere, ohne eigenen Kanal
die Community), zusätzlich **„Öffentliche Threads erstellen“ und „Nachrichten
in Threads senden“** – fehlt eins, sagt die Kanalliste „ohne Threads:
Turnier-Meldungen einzeln“.

Erfolge gehen seit #566 in keinen Kanal mehr; die Person selbst bekommt die
Gratulation (Discord III Teil 3, #568).

## Schalter je Ereignis

Neue Ereignisse sind **aus**, bis man sie einschaltet: *News veröffentlicht*,
*Event angekündigt*, *Neuer Mitgliedsantrag*, *Neue Kontaktanfrage* und die
Gegenstücke für Mitglieder und intern (#605, Abschnitt „News und Events“). An sind
die Turnier-Meldungen (Anmeldung offen, Check-in offen, live, Teilnehmer
streamt, beendet, Ergebnisse) – sie stehen im Thread des Turniers – und die
Fast-Lap-Bestzeit.

Wer einen Schalter einschaltet, bekommt **nicht das Archiv** in den Kanal:
Gemeldet wird nur, was ab dann veröffentlicht wird (und nichts, was älter als
24 Stunden ist).

## News und Events

- Ein Job sieht jede Minute nach. Damit gilt dasselbe für „sofort
  veröffentlicht“ und „geplant für 18 Uhr“, und jede News, jedes Event wird
  genau einmal geprüft.
- Die Meldung trägt Bild (Banner), Link, bei Events Zeit **in Wiener Zeit mit
  „Uhr“**, Ort, Anmeldeschluss und Plätze.
- Im Formular von News und Events: **„So sieht die Meldung aus“** zeigt
  dasselbe Embed und sagt, ob und wohin es ginge – oder warum nicht (Bot aus,
  kein Kanal, privat, Schalter aus). Der Haken **„Ohne Discord
  veröffentlichen“** gilt für genau diesen Eintrag.
- **Wohin nach Sichtbarkeit (#605):** öffentlich (auch „Community“) in News bzw. Events und
  Turniere, „nur Mitglieder“ in den **Mitgliederkanal** (mit Text, Bild, Zeit und Ort – Discord-Termine
  sind serverweit sichtbar, darum steht beides in der Meldung), „intern“ an den **Vorstand** – dort
  nur Titel, Zeit, Ort und Link, nie der Text. Jede Art hat ihren eigenen Schalter (*News für
  Mitglieder*, *Event für Mitglieder*, *News intern (Vorstand)*, *Event intern (Vorstand)*, alle
  Standard aus). Im Discord den Mitgliederkanal so einstellen, dass nur die Rolle „Mitglied“ ihn
  sieht (Kanal → Bearbeiten → Berechtigungen: @everyone „Kanal ansehen“ aus, die Rolle an).
- Nie gemeldet: Entwürfe und Vergangenes.

## Turniere: ein Thread je Turnier (#572)

- Die erste Meldung eines Turniers – meist „Anmeldung offen“ – steht im Kanal mit Spiel,
  Format, Plätzen und Banner. Darunter öffnet der Bot einen Thread „🏆 Turniername“.
- Alles Weitere steht im Thread, kurz und ohne Wiederholung: Check-in offen (mit Frist), jetzt
  live, Streams von Teilnehmern, das Bracket (angepinnt, nach jedem Ergebnis bearbeitet),
  beendet, Ergebnisse veröffentlicht. Der Kanal zeigt je Turnier genau eine Meldung.
- **Vor-Ort-Turniere (#1135):** Die Turnierleitung checkt ein – der Thread sagt „Check-in vor Ort: Bitte bis …
  bei der Turnierleitung melden“, Titel „Check-in vor Ort“, Knopf „Zum Turnier“ statt „Zum Check-in“
  (`tournament_rules.self_checkin_allowed`, dieselbe Prüfung wie App, Startseite, Erinnerungen und Mail).
- **Bracket als Bild (#575):** `services/bracket_image.py` zeichnet mit Pillow (ohne Browser) jede K.-o.-Phase:
  Abschnitte (Winner, Loser, Grand Final), Runden als Spalten, Karten mit Namen und Ergebnis, Linien im Baum.
  `discord_bracket.build_with_image` baut Einbettung und Bild aus denselben Daten; das PNG hängt als
  `attachment://bracket.png` an der Nachricht (`send_embed`/`edit_embed` mit `files`, Bearbeiten ersetzt den
  Anhang). Die Prüfsumme des Baums (`signature`, auch frühere Runden) steht im Inhalt - ein neues Bild nur bei
  Änderung. Tabellenphasen und Bäume mit mehr als 32 Partien je Runde bleiben ohne Bild; scheitert die
  Zeichnung, geht die Einbettung trotzdem hinaus. Schrift: DejaVu im Container (`fonts-dejavu-core`).
- Der **Endstand** ist die letzte Nachricht im Thread: Beim Ende setzt der Bot das Bracket mit
  Podium neu ans Ende, die alte Fassung verschwindet; kommt danach noch „Ergebnisse
  veröffentlicht“, wandert er wieder nach unten. Discord archiviert den Thread nach einer Woche
  Ruhe; eine neue Meldung öffnet ihn wieder.
- **Endstand nachziehen (#2375, #2494):** Verfahren, Vorfälle, Ergebnis-Korrekturen, Liga-Wertungen, Austritt und
  Disqualifikation sowie das erneute Beenden eines wieder geöffneten Turniers merken das Bracket mit `revise` vor
  (`discord_bracket_state.request_refresh`). Ein stehender Endstand mit geändertem Inhalt wird dann an seinem Platz
  bearbeitet – kein Neu-Post, kein Rückfall auf den Hauptserver; gleicher Inhalt bleibt unberührt, im laufenden Turnier
  ändert `revise` nichts. Ein vorübergehender Fehler (Bot offline, Zeitüberschreitung, Discord 5xx oder 429) wird in den
  nächsten Läufen wiederholt, höchstens `REVISE_ATTEMPTS` (3) Mal, gezählt in `revise_failures` am Stand der Bahn; ein
  bleibender (Nachricht, Kanal oder Rechte weg, andere HTTP-Fehler) wird einmal notiert. Discord bearbeitet in einem
  archivierten Thread nichts: `edit_embed` öffnet ihn kurz und archiviert ihn danach sofort wieder. Steht der Endstand
  im Thread und kommt eine neue Meldung darunter (etwa „Beendet“ nach dem erneuten Beenden), gilt weiter die Regel
  „Endstand ist die letzte Nachricht“: er wird neu ans Ende gesetzt, auch wenn ihn jemand gelöscht hatte (#572).
- Gemeldet wird jeder Statuswechsel, egal woher: Knopf der Turnierleitung, Turnier-Formular,
  Anlegen mit Status, Zeitplan (Anmeldung öffnet, Check-in, Start, Ende), Start an einer
  Station, Gruppen- und Swiss-Runden. Vor #572 blieben die Wechsel aus dem Zeitplan stumm.
- **„Ohne Discord“** im Turnier-Formular hält das Turnier ganz heraus: keine Meldung, kein
  Thread, kein Bracket, kein Discord-Termin. Was nicht für alle sichtbar ist, geht nie in einen
  öffentlichen Kanal.
- **Bracket je Server (#628):** Bahnen statt eines Ziels (`discord_bracket._lanes`): mit Spielserver nach der Regel
  von „Turnier: jetzt live“ (`ROUTE_KEY`) im Turnier-Thread dort (`discord_bracket_by_guild.<Server>`), am Hauptserver
  (`discord_bracket_embed`) nur bei „beide voll“; nimmt der Spielserver nicht an, voll am Hauptserver. Jede Bahn hat
  eigene Bremse und eigenen Endstand (`note_message` kennt den Stand je Server); der Sammler holt auch Beendete,
  deren Bracket nur auf einem Spielserver steht.
- **Turniere „nur Mitglieder“ (#910)** melden sich im Kanal „Mitglieder (privat)“ am Hauptserver:
  Ankündigung, eigener Thread (`discord_thread_members`), darin Check-in, live, Streams und das
  Bracket. Keine Routing-Regel, kein Spielserver, kein Querverweis; ohne Mitgliederkanal
  `members_channel_missing` im Log und keine Nachricht. War das Turnier vorher öffentlich, bearbeitet
  der Bot die öffentliche Bracket-Nachricht nicht weiter – das Bracket beginnt im Mitgliederkanal
  neu. `/bracket` bietet nur öffentliche Turniere an. „Intern“ und versteckte Turniere bleiben draußen.
  Code: `discord_threads.members_only` und der Parameter `members` in `_deliver_on`/`_send`,
  `discord_bracket.refresh`, `tournament_streams.discord_tournament`.
- Darf der Bot keine Threads öffnen, geht nichts verloren: Die Meldungen stehen wie früher
  einzeln im Kanal, der Grund beim Ziel, im Versand-Log und in der Tageszentrale. Ist das Recht
  nachgetragen, öffnet die nächste Meldung den Thread. Wird der Thread gelöscht oder ein anderer
  Kanal gewählt, beginnt die nächste Meldung einen neuen.
- Die Vorschau unter Verbindungen → Discord zeigt je Turnier-Meldung, wo sie landet („im Kanal ·
  öffnet den Turnier-Thread“ oder „im Turnier-Thread“), in der kurzen Fassung des Threads.

## Erfolge

- Erfolge werden vergeben, **sobald etwas passiert** (bestätigtes Ergebnis,
  Turnierabschluss, Bestzeit …) – nicht erst beim Profilbesuch. Dazu alle 15
  Minuten eine Runde über die zuletzt Aktiven und einmal am Tag über alle.
  Stand und „Alle jetzt auswerten“: Admin → Content → Erfolge.
- Die Person selbst erfährt es **gebündelt**: mehrere Erfolge innerhalb einer
  Minute ergeben eine Benachrichtigung („3 Erfolge freigeschaltet“) – in der
  App, per Push und, mit Discord als Kanal, als **Gratulation vom Bot** (#568):
  „Stark, Paula! 2 Erfolge freigeschaltet“ mit Erfolgsnamen, Gruppe, Punkten,
  Farbe der höchsten Stufe und dem Weg zum Profil-Reiter „Erfolge“. Das Thema
  „Erfolge“ in den Benachrichtigungen schaltet es je Kanal ab; eine E-Mail
  dafür gibt es nicht. Negative Auszeichnungen werden nie gemeldet. In einen
  Kanal geht nichts mehr.

## Knöpfe unter den Meldungen (#573)

Unter jeder Meldung steht ein Link-Knopf zur passenden Seite – ein Klick statt Suchen:
„Zur Anmeldung“ (Anmeldung offen), „Zum Check-in“, „Bracket ansehen“ (live, beendet,
Ergebnisse und unter dem Bracket selbst), „Event ansehen“, „Weiterlesen“ (News),
„Bestenliste“ (Fast Lap), „Zuschauen“ und „Profil“ (Stream; das Profil nur, wenn es öffentlich
ist), „Im Admin öffnen“ (Vorstand). Direktnachrichten tragen ihren Knopf je Thema – die
Gratulation zu Erfolgen „Profil“. Link-Knöpfe melden nichts an den Bot zurück; „erneut senden“,
die Vorschau im Formular und die Beispiele unter Verbindungen → Discord zeigen dieselben Knöpfe.

## Wenn etwas nicht ankommt

- Darf der Bot in einem gewählten Kanal nicht schreiben oder gibt es den Kanal
  nicht mehr, steht das in der **Tageszentrale** und beim Ziel in den
  Einstellungen – mit dem Klickweg zu den Berechtigungen.
- Ist der Bot aus oder nicht verbunden, steht die Meldung als „nicht gesendet“
  mit Grund im Versand-Log (Betrieb & Logs → Ereignisse, Quelle E-Mail/Discord).
- Eine fehlgeschlagene Meldung lässt sich aus dem Versand-Log erneut senden –
  immer an dasselbe Ziel, nie an ein anderes. Kanal und Nachrichten-ID jeder
  gesendeten Meldung stehen im Log – die Grundlage, um Nachrichten später zu
  bearbeiten (Discord IV).

## Discord als persönlicher Benachrichtigungskanal (#567)

Wer sein Discord-Konto verknüpft hat, kann unter Profil → Benachrichtigungen den Kanal
**Discord** einschalten (Standard aus): dieselben Benachrichtigungen wie In-App und Push kommen
dann als **Direktnachricht vom Vereins-Bot** – Titel, Text, Link zur Website; die Themen-Schalter
gelten wie bei Push. Ohne Verknüpfung gibt es den Kanal nicht.

- Nie in einer Direktnachricht: Nachrichtentexte anderer Personen (nur „du hast eine Nachricht“
  mit Link), Moderation, Zahlungsdaten. Was nicht per Push geht, geht auch nicht per Discord.
- Discord stellt Direktnachrichten nur zu, wenn die Person mit dem Bot einen Server teilt und
  „Direktnachrichten von Servermitgliedern“ erlaubt. Lehnt Discord ab, bleibt es bei In-App und
  Push; die Website merkt sich das (`discord_dm_blocked_at`) und zeigt in den Einstellungen den
  Klickweg. Klappt es wieder, verschwindet der Hinweis.
- Bot aus oder nicht verbunden: keine Direktnachricht, Grund im Versand-Log (Ziel `dm`).
- Code: `services/discord_dm.py` (`send_discord_dm_for_notification`, `dm_content`, `dm_state`),
  `notification_preferences.discord_allowed`, `BotRunner.send_dm`; der Fan-out sitzt in
  `user_notifications.create_user_notification` neben Push.

## Discord auf der Website (#581)

Die Website zeigt, dass im Discord was los ist – aus dem **Server-Widget** von Discord, ohne
Bot-Recht und ohne die geschützten Presence-Intents:

- **Startseite:** unter den Vereinszahlen eine Leiste „Discord: 42 online · 5 im Voice“ mit
  „Beitreten“ (die Einladung aus den Einstellungen, sonst die des Widgets).
- **Mitgliederbereich (Web und App):** „Discord jetzt“ mit je belegtem Sprachkanal Name und Zahl
  („Turnier-Lobby: 4“).
- **Nie Namen von Personen:** das Widget liefert sie mit, der Server verwirft sie beim Abruf.
  Gezählt werden nur die Sprachkanäle, die das Widget selbst zeigt – private bleiben unsichtbar.

Einschalten im Discord: **Servereinstellungen → Widget → „Server-Widget aktivieren“**. Die
Server-ID kommt vom Bot (oder aus „Discord-Bot“ → Server-ID). Ein Job holt das Widget jede Minute;
ein Stand älter als fünf Minuten wird nicht gezeigt, niemand online heißt keine Leiste. Ist das
Widget aus oder der Server unbekannt, verschwindet die Anzeige, und der Bot-Kasten sagt unter
„Discord auf der Website“, wo man es einschaltet („Jetzt prüfen“ fragt sofort neu).
## Mehrere Server (Discord VI, #624)

Ein Bot-Token kann auf beliebig vielen Servern sein – es braucht keinen zweiten Bot. Unter
Verbindungen → Discord → Reiter **„Server“** stehen alle Server, auf denen der Bot ist:

- **Genau ein Hauptserver.** Nach dem Deploy ist es der heutige (die eingetragene Server-ID, sonst
  der erste); er bekommt alle Meldungen wie bisher und lässt sich nicht ausschalten. „Zum
  Hauptserver“ macht einen anderen zum Hauptserver, der bisherige wird Unterserver.
- **Neue Server** erscheinen von selbst (Bot beitreten, verlassen, umbenennen) – als
  **ausgeschalteter Unterserver**, bis du sie einschaltest. Verlassene bleiben mit Hinweis sichtbar.
- **„Bot auf einen weiteren Server holen“:** der Einladungslink mit denselben Rechten.
- **Prüfen** je Server: Bot anwesend, fehlende Rechte in Worten mit Klickweg, beim Hauptserver die
  Kanäle je Zweck mit dem letzten Versand. **Test:** am Hauptserver in den privaten Testkanal, am
  Unterserver in dessen Systemkanal – öffentlich, darum erst nach Bestätigung.
- **Einladungslink** je Server: eintragen oder vom Bot erzeugen lassen (unbegrenzt gültig); **Notiz**.
- Code: `services/discord_guilds.py` (`reconcile`, `update_guild` mit der Ein-Haupt-Regel, `health`,
  `send_test`), Sammlung `discord_guilds`, Routen `routes/discord_guild_routes.py`
  (`/api/settings/discord/guilds…`), Bot `_sync_guilds`/`create_invite`.

**Kanalziele je Server (#625).** Jeder Server hat seine Kanäle; wer was bekommt, regelt eine
Stelle (`discord_service.resolve_target` mit dem Server):

| Ziel | Hauptserver | Unterserver |
| --- | --- | --- |
| Community | „Kanäle je Zweck“ | eigener Kanal (Reiter „Server“); ohne ihn kommt dort nichts an |
| News, Events und Turniere | eigener Kanal, sonst Community | eigener Kanal, sonst Community **desselben** Servers |
| Vorstand, Betrieb, Test, Mitglieder | „Kanäle je Zweck“, nie ein Rückfall | **gibt es nicht** – Versuch = Fehler mit Protokoll, keine Nachricht |

Nie fällt etwas auf einen anderen Server zurück. Ein ausgeschalteter oder verlassener Server bekommt
nichts. Die „Kanäle je Zweck“ sind die des Hauptservers (sie werden in seinen Eintrag gespiegelt);
wird ein anderer Server Hauptserver, wandern seine öffentlichen Kanäle dorthin, die privaten sind neu
zu wählen. Die Vorschau unter „Meldungen“ zeigt je Server, wohin jede Meldung ginge. Jeder Aufrufer von
`send_to` sagt, welchen Server er meint (`guild_id`, sonst der Hauptserver) – ein Test zählt sie.

**Spiel → Server (#626).** Im Spielformular (Admin → Spiele) wählst du den Discord-Server eines
Spiels; leer heißt **erben**: eine Spielversion nimmt den Server ihres Hauptspiels, ohne alles gilt
der Hauptserver. Ein ausgeschalteter oder verlassener Server zählt nicht – dann gilt die nächste Stufe.
Der Reiter „Server“ zeigt umgekehrt je Server die **Spiele auf diesem Server** (eigene und geerbte).

- **Spielkarten unter „Über uns“** zeigen den eigenen Server eines Spiels mit „Beitreten“; der
  Hauptserver steht schon im Footer. **Turnierseite:** Kachel „Discord-Server für …“ mit dem Spielnamen (oder
  „Unser Discord-Server“) mit Name, Symbol, Mitgliederzahl und Einladung.
- **„Du bist dabei“** sieht nur die angemeldete Person selbst, und nur mit verknüpftem Discord – sonst
  steht nur die Einladung da. Der Bot prüft die Mitgliedschaft (Zwischenspeicher fünf Minuten, Beitritt
  und Austritt meldet er sofort); ist er offline, bleibt der Status offen statt „nein“.
- **Mitgliederbereich** (Web und App): alle eingeschalteten Server mit eigenem Status.
- **Nach dem Verknüpfen** schickt der Bot einmal je Discord-Konto eine Direktnachricht mit den Servern,
  die zu den eigenen Spielen passen (Lieblingsspiele und Turnier-Anmeldungen) – nur als DM, nie in einen
  Kanal; sie steht im Log und lässt sich nicht „erneut senden“.
- Ausgeschaltete Server erscheinen nirgends öffentlich. Footer und Kontaktseite behalten die Einladung
  des Hauptservers (`discord_invite_url`); ohne eigene Einladung nimmt der Hauptserver diese.
- Erfolge: der Zähler `discord_guilds_joined` (auf wie vielen eingeschalteten Servern jemand ist).
- Code: `services/discord_guilds.py` (`guild_for_game`, `public_server`, `own_status`, `member_servers`,
  `note_membership`, `greet_linked`), Sammlung `discord_memberships`, Routen `GET /api/games/{spiel}/discord`,
  `GET /api/games/discord-servers` (Auswahl im Formular), `GET /api/membership/discord-servers`, Bot
  `member_status`, `on_member_join`/`on_member_remove`.

**Einbettungen und Termine je Server (#628).** Ein eingeschalteter Unterserver zeigt nur seine Spiele
(eigene und geerbte, wie im Reiter „Server“):

- **Einbettungen** Rangliste und Nächste Termine je Unterserver (Reiter „Einbettungen & Termine“ →
  „Spielserver“, Kanal aus der Liste dieses Servers). Rangliste = Saisonpunkte aus Turnieren und
  Fast-Lap-Challenges dieser Spiele (`aggregate_leaderboard(source_ids=…)`), das Spiel hinter dem
  Saisonnamen; Termine = deren Turniere und Challenges (Events tragen kein Spiel). Der Erfolg der Woche
  bleibt am Hauptserver. Zustand am Server-Eintrag (`discord_guilds.embeds.<art>`), dieselbe Bremse
  (eine Bearbeitung je Minute und Nachricht), der Sammler alle zehn Minuten fasst alle Server an. Ohne
  zugeordnetes Spiel postet der Bot nichts und nennt den Grund.
- **Discord-Termine:** ein öffentliches Turnier, dessen Spiel einen eigenen Server hat, bekommt den Termin
  dort (`discord_scheduled_guilds.<server>`); am Hauptserver (`discord_scheduled_event`) zusätzlich,
  solange der Server „Auch am Hauptserver“ (`mirror_events`, Vorgabe an) hat. Änderung und Absage an beide;
  Spiegelung aus → Absage am Hauptserver; Server aus/verlassen → Termin zurück an den Hauptserver, der am
  Unterserver wird abgesagt. Nicht Öffentliches nie auf einen Unterserver. Darf der Bot auf einem Server
  nichts (fehlendes Recht, Server nicht gefunden), versucht der Lauf es dort einmal und überspringt ihn –
  so verbraucht ein falsch eingestellter Server nicht die Aufrufe der anderen.
- Code: `services/discord_embeds.py` (`refresh(…, guild_id=)`, `server_games`, `_targets`),
  `services/discord_scheduled.py` (`targets`, `sync`), `update_guild` nimmt `embeds` und `mirror_events`
  (nur Unterserver), Route `POST /api/settings/discord/guilds/{server}/embeds/{art}/refresh`.

Versand je Spiel (#627), Brackets, Rollen und Befehle je Server folgen in den weiteren Teilen.

### Weitergabe und Statistik (#631)

- **Ankündigungen folgen:** kein Kopieren durch den Bot. Der Sammelkanal liegt am Hauptserver
  (`settings.discord.forward.channel_id`); je eingeschaltetem Unterserver folgt der Bot dem gewählten
  Ankündigungskanal (`TextChannel.follow`, braucht im Sammelkanal „Webhooks verwalten“). Der Stand kommt von
  Discord – den Folge-Webhooks im Sammelkanal –, also gilt auch von Hand Eingerichtetes. Fehlt Recht oder
  Ankündigungskanal, nennt die Übersicht den Klickweg. Die Kanalliste trägt dafür `news` und `can_webhooks`.
- **Mitteilung verteilen:** `/verteilen` (Bereiche Turnierleitung, Vereinsverwaltung, System – über das
  verknüpfte Konto) und das Formular im Reiter „Weitergabe“. Erst `plan` (Vorschau, je Server der Kanal des
  Ziels), dann `send`: je Server ein `send_to` mit Fußzeile „verteilt von … vom …“, Ereignis
  `staff.distribute`, im Versand-Log mit Server; das Verteilen selbst als Adminaktion `discord.distribute`
  (wer, wohin, wie viele – nicht der Text). Nur öffentliche Ziele, keine Erwähnungen.
- **Statistik je Server:** `discord_guild_stats` (Server, Tag, Nachrichten, Beitritte, Austritte – nur Zahlen)
  und `discord_guild_active` (Server, Tag, verknüpftes Konto – 35 Tage, in Auskunft und Löschung). Gezählt
  wird in `handle_message`, wenn „Nachrichten zählen“ an ist; die Erfolge bleiben **ein** Zähler je Person
  über alle Server (`users.discord_messages_count`).
- Code: `services/discord_follow.py`, `services/discord_distribute.py`, `services/discord_stats.py`,
  Routen `GET/PUT /api/settings/discord/forward`, `POST …/forward/{server}`, `GET/POST …/distribute`,
  `GET …/stats`; Web `DiscordForwardPanel.jsx`, `DiscordStatsPanel.jsx`.

## Gestaltung und Stream-Meldungen (#866)

**Gestaltung** (Verbindungen → Discord → Reiter „Gestaltung“): Jede Meldungsart ist eine Vorlage im Discord-Format –
Farbe, Text über dem Kasten, Autorzeile mit Bild, Titel mit Link, Text, Felder, Bild rechts, großes Bild, Fußzeile mit
Symbol, Zeitstempel. Platzhalter in geschweiften Klammern (`{streamer}`, `{title}` …) füllt die Website; was in `[[ … ]]`
steht, erscheint nur, wenn jeder Platzhalter darin einen Wert hat. Listen (Live jetzt, Nächste Events, Rangliste) zeigen
je Eintrag eine Zeile (`row` → `{rows}`) oder ein Feld (`row_field`). Bearbeiten als Formular oder JSON, Vorschau vom
Server mit Beispielwerten oder echten Daten, „Standard wiederherstellen“, Testnachricht in den Testkanal (erwähnt
niemanden). Gespeichert wird nur, was die Prüfung besteht (Platzhalter, Adressen, Farbe, Discord-Grenzen, nie
`@everyone`/`@here`). Werte aus der Website werden dort, wo Discord Markdown zeigt, entschärft.

Gestaltbar: Stream gestartet, Stream beendet, die Antwort auf /wer-streamt, die angehefteten Einbettungen (Nächste
Events, Rangliste, Erfolg der Woche) und seit Teil 2 die **Meldungen**: News, Event, Turnier-Ankündigung und Turnier im
Thread. Für sie liefern `discord_announcements.news_values`/`event_values`/`tournament_values` die Werte (volle
öffentliche Adressen), `designed_news`/`designed_event`/`designed_tournament` hängen die gerenderte Einbettung an die
Meldung (`discord_design.designed`), und `send_event`/`send_to` senden sie unverändert (`embed=`, `content=`; das Log
hält sie für „erneut senden“ fest). Dieselben Funktionen bauen die Vorschau im Formular, die Beispiele unter
„Meldungen“ und die Vorschau mit echten Daten (`_message_values`). Interne Meldungen an den Vorstand bleiben ohne
Vorlage. Querverweise am Hauptserver (#627) sind absichtlich nicht gestaltbar - sie tragen nie den Inhalt.

**Vereinsstil an einer Stelle (#2785):** `services/discord_style.py` hält Akzent (`ACCENT` = #23AAE1), Fußzeile
(`FOOTER_TEXT` = Vereinsname), Löwe (`LOGO_PATH`) und die Statusfarben (`STATUS`: live, ended, success, error, gold).
`house_style` läuft an jeder Sendestelle des Bots (`BotRunner.send_embed`, `edit_embed`, `send_dm`, `answer_kwargs`,
die Vorschau von `/verteilen`) und in den Vorschauen der Verwaltung (Gestaltung, Meldungen, Willkommen). Es ergänzt
nur, was fehlt, und ist idempotent; der Test `tests/test_discord_style_unit.py` prüft jede Vorlage und die Sendestellen.
Neue Nachrichtenarten brauchen deshalb keine eigene Fußzeile oder Farbe - nur eine Statusfarbe, wenn sie etwas bedeutet.
Die Text-Regeln der Markenlinie stehen ebenfalls dort (`wording_problems`, `FAST_LAP`, `INVITE`, `LINKTREE_URL`);
`discord_design.validate` lehnt Vorlagen mit einem Verstoß ab (Platzhalter zählen nicht mit).
Einstellbar ist der Stil an einer Stelle (#2785 Teil 2): `GET/PUT/DELETE /api/settings/discord/style` und
`POST …/style/preview` (Bereich `system` wie die übrige Gestaltung) speichern Akzentfarbe, Fußzeile und Bild im Dokument `discord_design` (Feld
`style`). `clean_style` prüft (#RRGGBB, nicht das alte Cyan, Fußzeile mit dem Vereinsnamen und ohne Verstoß gegen die
Text-Regeln, Bild als https-Adresse oder Pfad der Website); `house_style` liest den Stil bei jeder Nachricht
(`load_style` → `resolved_style`), ohne Datenbank gilt der Standard. Die eingestellte Akzentfarbe ersetzt den
Standard-Akzent, Statusfarben bleiben; der bloße Vereinsname in einer Fußzeile wird zur eingestellten Fußzeile.

**Server-Emojis per Name (#2239):** `services/discord_emojis.py`. Vorlagen und Meldungen schreiben `{emoji:name}`;
`discord_design.render` lässt den Platzhalter stehen, erst `discord_runtime.dressed` (vor `house_style`, an denselben
Sendestellen) setzt ihn mit der Emoji-Liste des Zielservers ein – `<:name:id>`, animiert `<a:name:id>`. Fehlt das
Emoji, fällt die Stelle samt einem Leerzeichen weg (nie `<:name:0>`); ein danach leeres Feld oder leerer Text fällt
ganz weg. Direktnachrichten nehmen die Emojis des Hauptservers. Die Liste je Server ist zehn Minuten gecacht
(`REFRESH_SECONDS`, aus `guild.emojis`) und liegt als `discord_guilds.emoji_list` am Verzeichnis, damit die Vorschau
sie auch ohne Bot kennt (`BotRunner.server_emojis`). Dazu `{rang_emoji}` (Rangliste, Erfolg der Woche: Löwenrang der
Person, `rang_01_jungtier` … `rang_12_loewenkoenig`; in der Rangliste nur mit gezeigtem Profil), `{spiel_emoji}`
(Turniere: `discord_emoji_name` am Spiel, sonst `game_<kurzname>`) und `{status_emoji}` (Turniere: `anmeldung_offen`
bei „Anmeldung offen“, `live_pulse_blau` bei „Jetzt live“). Werte aus der Website setzen kein Emoji ein
(`neutralize`). In Autorzeile und Fußzeile zeigt Discord keine Server-Emojis – `validate` lehnt sie dort ab. Die
Vorschau der Gestaltung hat eine Serverwahl (`guild_id`) und meldet fehlende Emojis (`missing_emojis`).

**Stream-Meldungen je Stream** (Reiter „Einbettungen & Termine“ → „Stream-Meldungen“): Sobald jemand aus dem Verein
live geht – dieselbe Regel wie die Startseite (aktive Mitgliedschaft, Mitgliederprofil) –, postet der Bot eine Meldung
in den gewählten Kanal, auf Wunsch mit Erwähnung **einer** Rolle (nur beim ersten Posten, `allowed_mentions` nur diese
Rolle). Alle zehn Minuten aktualisiert (Zuschauer, Titel, Spiel, neues Vorschaubild), am Ende zu „war live“ mit Dauer
und Höchstzahl – oder gelöscht. Höchstens fünf neue Meldungen je Lauf.

- Code: `services/discord_design.py` (`KINDS`, `render`, `validate`, `sample`, `template_for`; Einstellung
  `discord_design`), `services/discord_streams.py` (`sync` am Twitch-Abruf, `status`; Sammlung `discord_stream_posts`,
  Einstellung `settings.discord.streams`), `services/discord_embeds.py` liefert nur noch die Werte (`*_context`),
  Routen `routes/discord_design_routes.py` (`/api/settings/discord/design…`, `/api/settings/discord/streams`), Bot
  `send_embed(content=, mention_role_ids=)`, `edit_embed(content=)`, `list_roles`, `allowed_mentions`.

## Konten verknüpfen (Discord, Twitch, Steam)

Mitglieder verknüpfen im Profil → Socials ihr Discord-, Twitch- oder Steam-Konto per Anmeldung
bei der Plattform; der Eintrag wird befüllt und trägt „verifiziert“. Was ihr dafür einrichtet:

1. **Discord-App:** discord.com/developers → New Application → OAuth2. Client-ID und Client
   Secret unter Admin → Verbindungen → Discord eintragen. Unter „Redirects“ die Adresse
   `https://lionsquad.at/api/platform-links/discord/callback` hinterlegen (steht dort zum
   Kopieren). Am einfachsten dieselbe App wie der Bot.
2. **Twitch:** die Helix-App aus dem Twitch-Reiter genügt; in der Twitch Developer Console
   zusätzlich `https://lionsquad.at/api/platform-links/twitch/callback` als OAuth Redirect URL
   eintragen.
3. **Steam:** nichts einzurichten. Optional ein Web-API-Schlüssel (steamcommunity.com/dev/apikey),
   dann steht der Anzeigename statt der SteamID an der Verknüpfung.

Was die Website erhält: Kennung und Nutzer-/Anzeigename des Kontos (Steam: SteamID64) und den
Zeitpunkt – keine Passwörter, keine Freundeslisten, keine Nachrichten. Trennen geht jederzeit im
Profil; der Text bleibt, das Häkchen nicht. Ein Konto kann nur an einem Profil hängen.

**Fürs Verknüpfen werben (#2240):** Wer eingeloggt und noch nicht verknüpft ist, sieht im Start der Website und in
Mein Bereich der App die Karte „Discord verknüpfen“ (Rang-Rolle, Erfolge, Anmeldung per Discord) mit einem Klick zu
Profil → Socials; „ausblenden“ hält 30 Tage. Nach dem Verknüpfen kommt dort einmal „Discord ist verknüpft“ mit dem
Hinweis, was jetzt im Discord passiert (Markierung `discord_link_confirm_pending` am Konto, weg mit dem Wegklicken).
Route `GET /api/me/discord-link-hint` (`show`, `confirm`) und `POST …/close`. Im Discord pinnt der Bot je Server
einmal „So verknüpfst du dein Konto“ mit dem Knopf „Konto verknüpfen“ – ausgelöst im Reiter „Server“ unter
„Hinweis ‚Konto verknüpfen‘“, in den Kanal der Begrüßung; Aussehen unter Gestaltung → Begrüßung („Konto verknüpfen
(angepinnt)“, `link_hint`). Ein zweites Mal nur mit „Erneut senden“; der alte Pin wird dabei gelöst. Der Bot-Kasten zeigt dazu die Zahl
verknüpfter Konten und „zuletzt verknüpft“ (nur der Zeitpunkt). Code: `services/discord_link_pin.py`, Routen
`POST /api/settings/discord/guilds/{id}/link-pin` und `…/link-pin/preview`.

## Der Bot

Der Bot läuft **im Backend** mit – kein eigener Container, nichts in der `.env`. Alles, was er
braucht, steht unter Admin → Verbindungen → Discord → „Discord-Bot“. Er tut vier Dinge:

- **Meldungen** (#566): News, Events, Turnier-Meldungen, Fast-Lap-Bestzeiten, Vorstands-Hinweise
  und Betriebsalarme in die gewählten Kanäle – Abschnitt oben. Ist er aus, gibt es keine Meldungen.
- **Zählen:** Jede Nachricht eines verknüpften Mitglieds zählt eins hoch (für die Erfolge
  „Discord-Aktiv“). Gezählt wird die Zahl, nie der Inhalt – der Bot hat kein Recht, Nachrichten
  zu lesen. Nicht verknüpfte Konten zählen für die Erfolge nicht; in die Statistik je Server (#631) gehen ihre
  Nachrichten nur als Tageszahl ein. Andere Bots zählen nie.
- **Aktivität gibt XP (#2237):** Nachrichten und Minuten im Sprachkanal verknüpfter Konten bringen XP für den
  Löwenrang. Vorgaben des Vereins: 1 XP je Nachricht, höchstens 20 am Tag, mindestens 60 Sekunden zwischen zwei
  gezählten Nachrichten; 1 XP je 5 Minuten im Sprachkanal, höchstens 24 am Tag. Einstellbar unter Discord → Bot →
  „Aktivität gibt XP“, dazu Kanäle oder Kategorien ohne Wertung (Bot-Kanäle, Archiv) und Server ohne XP. Der Tag ist
  der Wiener Tag. Gespeichert werden nur Zahlen in der Tageszeile `discord_activity` (`xp_messages`, `xp_voice`,
  `voice_minutes`, `voice_steps`, `xp_message_at`); die XP selbst stehen in `xp_events` mit der Quelle
  `discord_message` bzw. `discord_voice`, die Gutschrift, die den Deckel füllt, trägt „Tagesdeckel erreicht“.
  Sprachkanal: Der Planer-Takt `discord_voice_xp` liest jede Minute den Voice-Zustand des Bots (Intent
  `voice_states`, nicht privilegiert) und schreibt allen verknüpften Personen in einem gewerteten Sprachkanal eine
  Minute gut – auch über Mitternacht und einen Neustart des Bots hinweg. Der AFK-Kanal zählt nie. Ist „Nachrichten
  zählen“ aus, gibt es auch keine Minuten.
- **Rollen:** Aktives Mitglied ↔ Rolle „Mitglied“, Vorstand ↔ „Vorstand“, Turnierleitung ↔
  „Turnierleitung“. Der Abgleich läuft alle zehn Minuten und auf Knopfdruck („Rollen jetzt
  abgleichen“). Der Bot fasst **nur diese drei Rollen und die Spiel-Rollen** an – andere Rollen
  bleiben, wie sie sind. Die Namen lassen sich in den Einstellungen ändern; fehlt eine Rolle im
  Discord, steht das dort.
- **Rollen je Server (#629):** der Abgleich läuft auf dem Hauptserver und jedem eingeschalteten
  Unterserver (`services/discord_roles.py`: `targets`, `scope_games`, `role_names`, `member_plan`;
  Laufzeit `BotRunner.sync_roles`/`_sync_guild_roles`). Spiel-Rollen je Hauptspiel (`game_role_name`:
  `discord_role_name` am Spiel, sonst „<Kurzname>-Spieler“) für alle mit Spielprofil (`game_ids` mit einer
  ID; Editionen zählen fürs Hauptspiel) oder aktivem Team-Kader (`team_squads`); am Hauptserver alle
  Hauptspiele, am Unterserver dessen Spiele. Abwahl `users.discord_game_roles = false`. Rollen über den
  Namen; „Fehlende Rollen anlegen“ (`discord_guilds.create_roles`) legt Vereinsrollen und benötigte
  Spiel-Rollen (erwähnbar) an. Höchstens `SYNC_LIMIT` (500) Änderungen je Lauf über alle Server. Ist die
  Mitgliederliste des Servers vollständig (`chunked`), fragt der Bot nie nach Leuten, die nicht dort sind.
  Stand je Server in `discord_guilds.roles_sync` (Änderungen, fehlende Vereinsrollen, Spiel-Rollen ohne
  Rolle, angelegt, Fehler).
- **Löwenrang als Rolle (#2233):** Schalter `settings.discord.rank_roles` (Admin → Bot & Aktivität,
  Vorgabe aus, ändern startet den Bot nicht neu). Dann gleicht `sync_roles` zwölf Rollen „Löwenrang · Jungtier“
  … „Löwenrang · Löwenkönig“ mit ab (`services/discord_rank_roles.py`): am Hauptserver, an Unterservern nur
  mit `discord_guilds.rank_roles`. Rang aus `user_xp.level` (`levels.rank_for_level`), genau eine Rang-Rolle je
  verknüpfter, nicht gesperrter Person; wer eine Rang-Rolle trägt und nicht verknüpft ist, verliert sie. Fehlende
  Rang-Rollen legt der Bot immer an – Farbe `#23AAE1` bis Rang 5, `#FFD700` ab Rang 6 (wie `loewenRang.js`),
  Icon = Rahmen aus `backend/assets/loewen_rang` (Kopie der 160-px-WebP, als PNG gesendet), nur mit der
  Server-Funktion `ROLE_ICONS` (Boost-Stufe 2). Einer vorhandenen Rang-Rolle ohne Icon gibt er eins.
  `discord_rank_refresh.refresh_soon` stößt den Abgleich nach Rangwechsel, Prestige, Rücknahme und Trennen an (fünf Sekunden
  gesammelt). Stand je Server in `roles_sync.rank_roles` (`icons`, `missing`). Andere Rollen, auch alte
  MEE6-Level-Rollen, fasst der Bot nicht an. Das Rang-Emoji `{rang_emoji}` in Vorlagen kommt aus #2239.
- **Aufstiegs-Meldung (#2238):** Ereignis `level.rank_up` (Vorgabe aus) ins öffentliche Ziel `rank_ups` („Aufstiege“,
  Rückfall auf Community), ohne Spielbezug – also nur der Hauptserver. `xp._level_up` merkt einen Rangwechsel nach oben
  in `discord_rank_ups` vor (eindeutig je `user_id:prestige:rank`, nie in der stillen Neuberechnung #2340); der Job
  `discord_rank_ups` (jede Minute) sendet, sobald der älteste Eintrag zehn Minuten alt ist, alle offenen in einer
  Meldung – je Person der höchste Rang. Genannt wird nur, wer `listed_accounts_query` erfüllt und
  `users.privacy_rank_ups_public` nicht auf `false` hat (Profil → Privatsphäre); entschieden beim Senden. Vorlage
  `rank_up` (Liste, Zeile je Person: `{name}`, `{rang_name}`, `{rang_emoji}`, `{level}`), kein Ping. Ab Rang 6
  `sticker_names=["TLS Pokal"]`: `BotRunner.send_embed` sucht den Sticker per Name in `guild.stickers`
  (`discord_emojis.guild_stickers`), fehlt er, geht die Nachricht ohne.
- **Spiel-Ränge aus den Rangfragen (#2243):** `discord_bot.on_member_update` gibt die Rollennamen vor und nach dem
  Wechsel an `discord_game_ranks.handle`. Erkannt werden Rollen `<Kürzel>_<Rang> Rang` (`V`, `R6`, `LoL`, `TFT`, `CS2`,
  `FN`, `AL`, `RL`; Ränge von unten nach oben in `GAMES`). Gemeldet wird nur ein neuer Rang über dem bisherigen – der
  bisherige kommt aus demselben Wechsel oder aus einer Abwahl der letzten zehn Minuten (`Memory`, nur im Prozess,
  nichts gespeichert); derselbe Rang je Server, Person und Spiel höchstens einmal in 24 Stunden. Ziel: `community` des
  Servers, auf dem die Rolle kam (`send_to(..., guild_id=…)`), Schalter `discord_guilds.game_rank_posts` (Vorgabe aus,
  Haupt- wie Unterserver, Admin → Server → „Spiel-Ränge melden“). Vorlage `game_rank` (`{name}` = Anzeigename am
  Server als Text, `{spiel}`, `{rang}`, `{rang_emoji}`), kein Ping. Das Emoji sucht `emoji_name` in `guild.emojis`:
  Präfix `V_Rank`, `al_rank` …, Vergleich ohne Groß-/Kleinschreibung, `_` und `-`; bei den obersten zwei Rängen zuerst
  `…_anim`. CS2 darf „Premier“ im Emoji-Namen weglassen. Fehlt das Emoji, fällt `{rang_emoji}` weg (#2239).
  **Profil:** `sync_roles` ruft `discord_game_ranks.sync_profiles` für dieselben Server auf, `on_member_update` bei
  einem geänderten Rang `remember_member`. Gespeichert an der Verknüpfung `platform_links.game_ranks` (je Server eine
  Liste: `code`, `game`, `rank`, `index`, `top`, `emblem_url`) – nur verknüpfte Konten; mit vollständiger
  Mitgliederliste heißt „nicht am Server“ keine Ränge, Server außerhalb des Abgleichs fallen weg, geschrieben wird nur
  bei Änderung. Emblem = Rang-Emoji des Servers (Top 2 als GIF): der Bot legt es einmal als
  `public/discord-emoji-<id>.png|gif` ab (`store_emblem`, nur echte PNG/GIF bis 512 KB), das Profil lädt es unter
  `/api/static/uploads/…` – Besucher laden nichts bei Discord. Fehlt das Emoji oder klappt das Ablegen nicht, bleibt das
  Emblem leer. `GET /api/users/public/{name}` liefert `game_ranks` (je Spiel der höchste Rang über alle Server, nur
  eigene Emblem-Adressen), wenn Discord in `verified_platforms` steht (für den Betrachter sichtbar) und
  `users.privacy_game_ranks_public` nicht `false` ist (Profil → Privatsphäre „Spiel-Ränge im Profil zeigen“, Vorgabe an;
  aus sieht nur die Person selbst sie). Das Profil zeigt den Kasten „Spiel-Ränge“ in der Seitenleiste. Trennen löscht
  die Verknüpfung samt Rängen.
  Offen: CoD-Server (`CoD_MP_*`, `CoD_WZ_*`).
- **Spiel-Rolle anpingen (#629 Teil 2):** Schalter je Ereignis mit Spielbezug (`settings.discord.pings`,
  `discord_service.ping_enabled` – nur wo `discord_routing.routable`). `send_event` hängt die Erwähnung an
  jede **volle** Meldung (`game_ping` → `discord_roles.ping_role_name` → `bot.role_id` auf genau dem Server,
  an den sie geht; `with_ping` setzt `content` und `mention_role_ids`). Der Querverweis am Hauptserver und
  private Ziele pingen nie (`send_to` nimmt die Erwähnung in privaten Zielen heraus). Fehlt die Rolle auf dem
  Server, geht die Meldung ohne Ping. „Erneut senden“ aus dem Versand-Log pingt nicht noch einmal.
- **Befehle:** `/naechstes-event`, `/turniere` (offene Anmeldungen), `/meine-erfolge` (nur
  verknüpft), `/status` (nur Vorstand) und seit #573 `/rangliste` (Top 10 der Saison),
  `/bracket` (Auswahl aus den laufenden öffentlichen Turnieren), `/wer-streamt`, `/mitglied`
  (eigener Stand mit Art und „seit“, nur verknüpft – nie Beitrag, Nummer oder Zahlungsdaten) und
  `/verknuepfen` (der Weg zum Verknüpfen). **Jede Antwort sieht nur die fragende Person**; was
  für alle gilt, steht in den angepinnten Einbettungen.
- **Befehle je Server (#630):** registriert als Server-Befehle auf dem Hauptserver und jedem
  eingeschalteten Unterserver (`BotRunner.sync_commands`, nie global; `command_targets` rechnet, wer
  sie bekommt). Beim Verbinden erst das Server-Verzeichnis, dann die Befehle; Ein/Aus oder Rollenwechsel
  im Admin registriert sofort nach, ein ausgeschalteter Server verliert sie (nur, wo sie standen:
  `discord_guilds.commands_at`; die Gesundheitsprüfung zeigt es). Ein Server ohne Recht hält die anderen
  nicht auf. Auf einem Spielserver filtern `/turniere`, `/naechstes-event` (Events mit einem Turnier
  dieser Spiele) und die Auswahl von `/bracket` auf dessen Spiele; `spiel:` (Autovervollständigung,
  mit Editionen) und `alle: True` überschreiben das. `/status` nennt Server, Spiele, Kanäle und die
  letzte Aktualisierung der Einbettungen. Code: `discord_commands.server_scope`, `answer_turniere`,
  `answer_naechstes_event`, `server_status_lines`, `game_choices`.

Zählen, Rollen und Befehle gelten nur für Konten, die im Profil verknüpft sind (Abschnitt oben).

**Willkommensnachricht (#574):** Wer neu auf den Server kommt, bekommt vom Bot eine
Direktnachricht – einmal je Person – mit den Knöpfen „Auf der Website anmelden“ und „Konto
verknüpfen“. Text unter Verbindungen → Discord → „Willkommensnachricht“ mit Vorschau und „An mich
senden“; `{name}` wird der Name im Discord, `{verein}` der Vereinsname. **Standard aus**, bis der
Text geprüft ist. Lässt jemand keine Direktnachrichten zu, passiert nichts – nur der Zähler steigt.
Gemerkt wird nur ein Hash der Discord-Kennung (`discord_welcomes`), nie Name oder Kennung; ein
vorübergehender Fehler darf beim nächsten Beitritt noch einmal. Braucht den Server Members Intent,
der für den Rollenabgleich ohnehin an ist.

**Begrüßung je Server (#2253):** Statt MEE6 begrüßt der Bot neue Mitglieder – je Server einstellbar im
Reiter „Server“ unter „Begrüßung“: **im Kanal** (Kanal wählen), **als Direktnachricht** oder beides, dazu
optional ein **Abschied** im selben Kanal. Vorgabe: alles aus. Die Karte kommt aus den Vorlagen der Gestaltung
(„Begrüßung“: `welcome_card`, „Abschied“: `farewell_card`) im Vereinsstil: Avatar, Name, „Mitglied Nr. …“ und der
eigene Text des Servers mit `{user}` (Erwähnung – pingt in der Karte nicht; in der DM der Name), `{name}`,
`{server}`, `{anzahl}` und `{emoji:name}` aus den Emojis dieses Servers. Darunter fest „Kanäle & Rollen“
(Onboarding des Servers) und „Konto verknüpfen“ – wer schon verknüpft ist, sieht stattdessen Löwenrang und
Vereinsrolle (den Löwenrang im Kanal nur, wenn „Aufstiege im Discord melden“ im Profil an ist). Niemand wird gepingt (kein Text über dem Kasten, `@everyone`/`@here` lassen sich nicht speichern),
Bots werden nicht begrüßt, wer binnen zehn Minuten wieder beitritt, wird nicht doppelt begrüßt, und höchstens ein
Abschied je zehn Minuten und Person. Das Gedächtnis dafür lebt nur im Bot-Prozess – gespeichert wird nichts.
Hat ein Server die Direktnachricht an, ersetzt sie dort die alte Willkommensnachricht (#574): niemand bekommt zwei.
„Vorschau“ (ohne und mit verknüpftem Konto, Abschied) und „An mich senden“ stehen direkt daneben.
Code: `services/discord_greeting.py`, Ereignisse in `discord_bot.wire` (Beitritt, Austritt), Routen
`POST /api/settings/discord/guilds/{id}/greeting/preview` und `…/greeting/test`.

**Moderations-Protokoll (#2254):** Statt des Audit-Logs von MEE6 meldet der Bot je Server, was dort
passiert. Einstellen im Reiter „Server“ je Server unter „Moderations-Protokoll“: einen Kanal wählen (ohne
Kanal ist das Protokoll aus) und jede Art einzeln an- oder abschalten – Beitritt (mit Kontoalter, Hinweis
bei Konten jünger als eine Woche) und Austritt, Bann, Entbann, Kick, Timeout, Rollen vergeben und
entfernen, Nickname, Kanäle und Rollen angelegt, geändert oder gelöscht, Einladungen, gelöschte und
bearbeitete Nachrichten. Kompakte Einbettungen mit einer Farbe je Art, ohne Vorschaubild; niemand wird
gepingt. Bei Nachrichten stehen nur Autor (wenn der Bot ihn kennt), Kanal und Zeit da – **nie der Inhalt**,
der Bot hat kein Message-Content-Intent. Wer etwas getan hat, kommt aus dem Discord-Audit-Log: Der Bot
braucht dafür das Recht **„Audit-Log anzeigen“** – ohne kommen Bann, Kick, Timeout, Rollen, Kanäle und
Einladungen gar nicht an; die Server-Prüfung nennt das. Bots erscheinen bei Beitritt, Austritt und
Nachrichten nicht.
Bann, Entbann, Kick und Timeout eines **verknüpften** Kontos stehen zusätzlich in der Moderation unter
„Personen“ (Sammlung `discord_moderation_log`) – auch wenn der Kanal oder die Art aus ist. Gespeichert
werden Konto, Server, Art, Grund, Ende des Timeouts, Name der Moderatorin oder des Moderators am Server
und der Zeitpunkt; nach **zwei Jahren** löscht MongoDB den Eintrag selbst (Entscheidung des Obmanns vom
07.12.2026, TTL auf `expires_at`), auch nach einer Kontolöschung. In der Auskunft steht er ohne wer es war.
Code: `services/discord_modlog.py`, Ereignisse in `discord_bot.wire` (`on_audit_log_entry_create`,
`on_raw_message_delete`, `on_raw_message_edit`, Beitritt und Austritt).

### Einrichten (einmalig, im Admin beschrieben)

1. discord.com/developers → dieselbe App wie fürs Konto-Verknüpfen → **Bot** → „Reset Token“ →
   Token unter „Bot-Token“ eintragen und speichern. Der Token wird verschlüsselt abgelegt und nie
   wieder angezeigt; leer lassen heißt behalten. Nur der Superadmin kann ihn entfernen.
2. Dort unter „Privileged Gateway Intents“ den **Server Members Intent** einschalten (für den
   Rollenabgleich). „Message Content“ bleibt aus – auch fürs Senden nicht nötig.
3. OAuth2 → URL Generator: Scopes `bot` + `applications.commands`, Rechte „View Channels“,
   „Send Messages“, „Embed Links“, „Read Message History“, „Manage Roles“, für die
   Turnier-Threads „Create Public Threads“ und „Send Messages in Threads“ – mit der Adresse den
   Bot auf den Server holen. Im Discord die Bot-Rolle in der Rollenliste **über**
   Mitglied/Vorstand/Turnierleitung ziehen, sonst darf er sie nicht vergeben.
4. „Bot verbinden“ anhaken. Der Stand (online/aus, Servername, letzte Aktion, letzter Fehler)
   steht direkt darunter. Die Server-ID ist nur nötig, wenn der Bot auf mehreren Servern ist.
5. Unter „Kanäle je Zweck“ je Ziel den Kanal wählen und „Test“ klicken.

Jede Änderung an Token, Server-ID, Rollen oder Zählschalter startet den Bot neu; „Bot verbinden“
aus hält ihn an – und damit auch alle Meldungen. Lehnt Discord die Verbindung ab (Intent im
Portal aus, Token falsch), steht der Grund als Klickweg unter „Letzter Fehler“, und der Bot
versucht es alle fünf Minuten von selbst wieder – nichts muss dafür neu gespeichert werden. Die
Konto-Verknüpfung läuft unabhängig vom Bot weiter.

## Tickets (#2252, Teil von #2251)

Tickets lösen den Ticket-Teil von MEE6 ab. Eine Anfrage (`contact_messages`) bleibt der eine Datensatz; der Raum
im Discord steht in `discord_tickets` (eine Zeile je Anfrage, eigene Löschfrist). Logik in
`backend/services/tickets.py`, discord.py-Schicht in `backend/services/discord_ticket_rooms.py`, Knöpfe
(`tls-ticket:<reply|claim|close|reopen>:<Ticket>`), Formulare und `/ticket` in `services/discord_bot.py`,
Routen unter `/api/tickets` (Einstellungen je Thema, öffnen/schließen/wieder öffnen aus der Inbox, `/mine` für
die eigene Liste). Einstellungen in `settings.tickets`. Grenzen: `MAX_OPEN_PER_PERSON` prüft `open_ticket`
selbst (alle Eingänge; erst Platz `opening` nehmen, dann die anderen zählen – nie mehr als die Grenze, auch
gleichzeitig), `/ticket` zusätzlich `DISCORD_REQUESTS_PER_WINDOW` je Stunde. Bedienung: [Handbuch 4.13](handbuch/discord.md#413-tickets-statt-mee6).

## Matchräume je Liga- und Online-Spiel (#1672)

Für jedes Spiel einer Liga-Staffel oder eines Online-Turniers kann der Bot einen privaten Raum anlegen: einen Textkanal und
einen Sprachkanal in einer Kategorie des Hauptservers. Hinein kommen die Spieler beider Teams, die ihr Discord-Konto
verknüpft haben und auf dem Server sind, und die Rolle der Leitung (ohne Angabe die Bot-Rolle „Turnierleitung“). Alle
anderen sehen den Raum nicht.

- **Einstellung:** je Liga-Season (`PUT /api/admin/leagues/seasons/{id}/discord/match-rooms`, Recht „Season konfigurieren“)
  bzw. je Online-Turnier ohne Liga (`PUT /api/admin/tournaments/{id}/discord/match-rooms`, Bereich Turniere): `enabled`,
  `category_id`, `lead_role_id`, `lead_hours` (Vorlauf vor dem Termin, Standard 72) und `keep_hours` (wie lange der
  archivierte Raum bleibt, Standard 24). Ohne Einstellung ist alles aus.
- **Wann:** beide Seiten stehen fest, das Spiel ist offen und der Termin liegt höchstens `lead_hours` voraus – ein
  laufendes oder strittiges Spiel auch ohne Termin. Beide Seiten müssen Teams mit mindestens einem verknüpften Spieler
  sein, sonst entsteht kein Raum.
- **Im Raum:** eine kurze Nachricht mit Termin und den Knöpfen „Matchseite und Map-Veto“ und „Ergebnis melden“
  (`/matches/{id}#ergebnis`).
- **Danach:** Ist das Spiel gewertet, kampflos, abgesagt oder gelöscht, geht der Sprachkanal weg, der Textkanal ist nur
  noch lesbar und heißt „archiv-…“. Nach `keep_hours` löscht der Job ihn.
- **Technik:** Job `match_rooms` alle 5 Minuten auf einem Server, eine Zeile je Spiel in `discord_match_rooms` (eindeutig
  nach `match_id`, nie zwei Räume). Scheitert Discord, versucht der Job es höchstens dreimal im Abstand von 30 Minuten
  (Bot offline und volle Kategorie zählen nicht, höchstens 20 Anfragen je Lauf). Speichern der Einstellung setzt die gescheiterten
  Spiele zurück (`reset_failures`); den Grund zeigt `GET …/discord/match-rooms` (`problem`). Der Bot braucht in der Kategorie „Kanäle verwalten“ und
  „Berechtigungen verwalten“. Logik in `backend/services/match_rooms.py`, discord.py-Schicht in
  `backend/services/discord_match_rooms.py`. Bleibt eine Zeile nach einem Absturz mitten im Anlegen auf `creating`, belegt der
  Job sie nach 15 Minuten neu (zählt als Versuch); sind die Versuche aufgebraucht, steht sie auf `given_up` mit Grund `stale`.
- **Datenschutz:** Die Zeile hält die Discord-Kennungen der hineingeholten Spieler (`discord_user_ids`). Löscht der Job den
  Raum, leert er sie; die Zeile bleibt nur noch mit Kanal-Kennungen stehen (Eintrag in `services/personal_data.py`).
- **Verwaltung:** Kasten „Matchräume im Discord“ (`MatchRoomsPanel`) im Reiter Termine der Season bzw. auf der Turnierseite eines
  Online-Turniers ohne Liga.
- **Grenzen:** Gibt es weder die eingetragene Rolle noch „Turnierleitung“ auf dem Server, entsteht kein Raum (`unknown_role`).
  Ein schon archivierter Raum geht nicht wieder auf, wenn das Ergebnis zurückgenommen wird.
- **Abgleich:** Solange das Spiel offen ist, gleicht der nächste Lauf die Spieler ab (`add_members`): Neu Verknüpfte und neue
  Teams kommen hinein, wen der Job selbst hineingeholt hat (`discord_user_ids` der Zeile) und wer nicht mehr dazugehört (Team weg,
  Konto getrennt, gesperrt), fliegt heraus. Von Hand Dazugenommene bleiben. Ohne Änderung geht kein Aufruf an Discord.
- **Turnier vorbei:** Steht das Turnier bzw. die Staffel auf beendet, veröffentlicht, archiviert oder abgesagt, werden auch die
  Räume nie gespielter Spiele archiviert.

## Für die Entwicklung

- `backend/discord_service.py`: `TARGETS`, `EVENTS`, `REASON_TEXTS`, `resolve_target`,
  `send_event` (Schalter, Ziel, Grenze privat/öffentlich), `send_to` (Bot aus, Kanal fehlt,
  Versand über `discord_bot.bot.send_embed`), `build_embed`, `target_status`, `broken_targets`.
  Die alten `send_discord`, `send_public_discord`, `send_ops_discord` sind dünne Hüllen darum.
  Versand-Log: `email_logs` mit `channel: "discord"`, `target`, `status` (sent/failed/skipped),
  `reason`, `channel_id`, `message_id`, `payload`.
- `backend/services/discord_bot.py`: reine Logik oben (`bot_settings`, `desired_roles`,
  `role_diff`, `counted_user`, `channel_row`, `sorted_channels`, Befehlstexte), Daten
  (`linked_discord_ids`, `count_message`, `wanted_roles_by_user`, `record_state`/`read_state`),
  `BotRunner` (`start_if_enabled`, `stop`, `apply_settings`, `status`, `sync_roles`,
  `list_channels`, `send_embed`) um discord.py. Routen `routes/discord_bot_routes.py`
  (`/api/settings/discord/bot/status|sync|restart`) und `GET /api/settings/discord/channels`,
  Job `discord_bot_roles` alle zehn Minuten, Start im Lifespan.
- `backend/services/discord_welcome.py` (#574): `greet` (Beitritt, `on_member_join`),
  `render` (Embed und Knöpfe für Vorschau, Test und Versand), `welcome_status`, `send_test`;
  Einstellung `settings.discord.welcome` {`enabled`, `text`} über `PUT /api/settings/discord`,
  dazu `POST /api/settings/discord/welcome/preview|test`.
- `backend/services/discord_commands.py` (#573): die Antworten der neuen Befehle als Rechnung
  (`answer_*`, `bracket_choices`, `membership_text`); `discord_bot.answer_kwargs` macht daraus die
  Antwort nur für die fragende Person. Link-Knöpfe: `buttons` an jeder Meldung
  (`discord_announcements`), `discord_service.resolve_buttons` macht volle Adressen,
  `discord_bot.clean_buttons`/`link_view` die Discord-Knöpfe (höchstens fünf).
- `backend/services/discord_announcements.py`: `announce_due` (Job, jede Minute),
  `news_message`, `event_message`, `preview`, `notify_board`.
- `backend/services/discord_threads.py` (#572): `status_changed` – die eine Stelle für jeden
  Statuswechsel eines Turniers (Route, Formular, Anlegen, Zeitplan, Station, Gruppen/Swiss über
  `status_written`) –, `deliver` (in den Thread, sonst in den Kanal und Thread öffnen),
  `note_message`. Am Turnier `discord_thread` {`channel_id`, `message_id`, `thread_id`,
  `last_message_id`, `error`}. `send_to`/`send_event` nehmen `thread_id`; im Log steht er mit.
  Bot: `create_thread`, `delete_message`, archivierte Threads öffnet er vor dem Schreiben wieder.
- `backend/services/achievement_queue.py`: `request_evaluation`, `process_queue`, `sweep`,
  `note_award`, `flush_awards` (nur noch Benachrichtigung an die Person).
- Migration 3 (`services/migrations.py`) verwirft gespeicherte Webhook-Adressen, Absendername
  und Avatar.
- **Neues Ereignis:** in `EVENTS` eintragen (Ziel, Beschriftung, Standard **aus**), über
  `send_event` senden, und ein Test, dass es mit privater Sichtbarkeit nicht an ein
  öffentliches Ziel geht. Tests stellen den Bot mit `monkeypatch.setattr(discord_bot.bot,
  "send_embed", …)` nach.
- `backend/services/discord_widget.py` (#581): `refresh` (Job `discord_widget`, jede Minute),
  `summarize` (nur Zahlen), `public_view` (in `/api/home/state` als `discord`), `member_view`
  (`GET /api/membership/discord-voice`), `admin_view` (`GET /api/settings/discord/bot/widget`,
  `POST …/widget/refresh`). Stand in `settings` mit `id: discord_widget`; die Server-ID merkt sich
  der Bot beim Verbinden (`discord_bot_state.guild_id`).
