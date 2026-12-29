# Löwen-Rang

Level 1–60 sind in 12 Ränge zu je fünf Level geteilt (Rang 12 = 55–60). Der Rang-Name ist zugleich der Titel:
Abzeichen, XP-Balken, Profil, App und Mails zeigen überall denselben Namen. Nach Level 60 zählt Prestige (fünf
Stufen, siehe unten), der Rahmen bleibt der Löwenkönig.

| Rang | Level | Name | Rahmen |
| --- | --- | --- | --- |
| 1 | 1–4 | Jungtier | Stahlring, Pfote |
| 2 | 5–9 | Fährte | Stahl, Krallenspuren |
| 3 | 10–14 | Rudel | Eisen, Löwenwappen |
| 4 | 15–19 | Jäger | Bronze, zwei Löwenköpfe |
| 5 | 20–24 | Silbermähne | Silber, Mähnenzacken |
| 6 | 25–29 | Goldmähne | Gold-Mähne |
| 7 | 30–34 | Löwenhaupt | großer Löwenkopf |
| 8 | 35–39 | Brüller | Löwe mit offenem Maul |
| 9 | 40–44 | Schwingen | Löwenschwingen |
| 10 | 45–49 | Obsidian | Schwarz-Gold, Lava-Risse |
| 11 | 50–54 | Sonnenlöwe | Sonnenmähne |
| 12 | 55–60 | Löwenkönig | Krone, Schwingen, Cyan-Flammen |

Neu geplant (#2755): ein Rahmen überall, Rang-Aufstieg mit Schmieden, Prestige mit Wirkung. Entwurf in
[`entwicklung/loewen-rang-2755.md`](entwicklung/loewen-rang-2755.md).

## Wo es steht

- Backend: `backend/services/levels.py` (`RANK_NAMES`, `rank_for_level`, `rank_view`). Der Level-Payload trägt
  `rank`, `rank_name`, `rank_from`, `rank_to` und `step` (Level innerhalb des Rangs).
- Web: `frontend/src/lib/loewenRang.js` (dieselben Namen, ein Test vergleicht sie mit dem Backend) und der Profilrahmen
  `frontend/src/components/tls/LevelAvatarFrame.jsx`. Jede Größe hat eine feste Fläche für Rahmen und Foto, gleich
  für alle Ränge: Profil 285 px (auf dem Handy 220), Karte 150, Liste 92, klein (Podest) 64. In Listen und klein nur
  die Grafik, ohne Glanz und Schild; mit „Bewegung reduzieren“ blendet der Glanz nur ein und aus.
- App (#1457): `mobile/src/lib/loewenRang.ts` rechnet wie das Web; beide Tests prüfen gegen dieselben Fälle in
  `frontend/src/lib/loewenRang.cases.json` (alle 60 Level, alle 12 Rahmen) - ändert sich die Rechnung auf einer Seite,
  wird die andere rot. Der Rahmen `mobile/src/components/LoewenRangFrame.tsx` hat dieselben Flächen (Profil 220, auf
  Tablets ab 640 Punkten Breite 285, Karte 150, Liste 92, Podest 64) und dasselbe Schild. Eingesetzt im Profil, in
  der Spielerliste (Community, Info-Center) und auf dem Podest der Bestenliste. Bewegung nur im Profil: Glanz über das
  Metall und eine schlanke Signatur mit Skia auf dem UI-Thread (höchstens sechs Teilchen, rund 30 Bilder je Sekunde,
  im Hintergrund still). Vier Arten nach der Web-Signatur desselben Rangs: Funken (Rang 1, 2, 4, 6), Glut (3, 7,
  10, 11), Frost (5, 9), Blitz (8, 12); das erste Level eines Rangs nur Glanz. Mit „Bewegung reduzieren“ steht alles
  still. In Ruhe (Glanz-Pause, keine Teilchen) wird kein Bild aufgezeichnet. In Listen und am Podest ist der Rahmen
  für Vorleser nur Schmuck - Level und Rang stehen im Namen des Eintrags - und hält oben Platz für den höchsten
  Überstand frei (Liste 7, Podest 5 Punkte). Das Schild wächst mit großer Schrift höchstens 1,3-fach und wird sonst
  kleiner statt breiter als die Fläche.

## Wochen-Aufgaben (#1669)

- Backend: `backend/services/weekly_tasks.py`. Vorrat in `weekly_tasks`, die Ziehung je Wiener Kalenderwoche in
  `weekly_task_weeks` (eine Abschrift der drei Aufgaben, fest für die Woche, je Quelle höchstens eine). Der Fortschritt
  zählt die `xp_events` der Woche mit der Quelle der Aufgabe; die Extra-XP sind eine XP-Gutschrift `weekly_task` mit dem
  Bezug `<Woche>:<Aufgabe>` - der eindeutige Index macht sie einmalig. Nach jeder passenden Gutschrift prüft `xp.grant`
  (über `xp.on_grant`, ohne Import-Kreis) gleich mit und zieht die Woche, falls das noch niemand tat - die Extra-XP
  kommen also auch ohne Blick auf Home oder Profil. Pflege unter `/api/admin/weekly-tasks` (Bereich `content`); ihr
  Abruf liest die Woche nur (`selection(create=False)`) und zieht sie nicht. `TASK_SOURCES` enthält nur Quellen mit
  echtem `xp.grant`-Aufrufer (`personal_best`, `vote`, `helper_hour` fehlen bewusst) - `test_jede_quelle_einer_aufgabe_hat_eine_echte_gutschrift`
  hält das fest. Web und App laden die Aufgaben mit der Seite nach (`useApiInvalidation`, `reloadKey` auf App-Start).
- Startvorrat (Beschluss des Obmanns, 07.12.2026): ein Spiel spielen (`match_played`), eine Zeit einreichen
  (`lap_valid`), ein Event besuchen (`event_attended`), je einmal und je 25 XP (Mitglieder mit Vereinsbonus). Mit drei
  Aufgaben aus drei Quellen stehen jede Woche genau diese drei an; legt die Redaktion mehr an, wird gezogen.
- Woher die Quellen kommen: `match_played`/`match_won` schreibt `services/match_xp.py` mit jeder Ergebnis-Meldung
  (`match_notifications.notify_match_result_confirmed`: bestätigt, Leitung, kampflos, Dispute, Korrektur), im Turnier wie
  in der Liga-Staffel. Was als Spiel zählt, regelt `services/match_winner.py` wie bei den Spiel-Erfolgen (kein Freilos,
  wer nicht antrat, bekommt nichts, Unentschieden ist kein Sieg). Eine Korrektur nimmt Sieg- bzw. Spiel-XP zurück, wo sie
  nicht mehr stimmen. Gilt ein Ergebnis gar nicht mehr („Rückgängig“ in `result_hold._revert_published`, ein Folgespiel,
  das eine Korrektur zurücksetzt), nimmt `match_xp.revoke_match_xp` alle Spiel- und Sieg-XP dieses Spiels zurück. Die
  Personen eines Spiels laufen nebeneinander (`MATCH_XP_PARALLEL`), damit große Lobbys die Meldung nicht aufhalten.
  `lap_valid` kommt aus `badges.on_lap_submitted`, `event_attended` aus `services/event_rewards.py`.
  Die Tests in `test_weekly_tasks_flow.py` erfüllen jede Startaufgabe über diese echten Wege.
- Abnahme: `scripts/abnahme_wochen_aufgaben.py` am lokalen Abnahme-Stand. Es erfüllt „Ein Spiel spielen“ mit einem
  bestätigten Testspiel über `notify_match_result_confirmed` und prüft Extra-XP genau einmal sowie den Rang.
- Rücknahme: nimmt `xp.revoke` eine zählende Gutschrift zurück (Turnier-Abmeldung, zurückgenommener Check-in) und fällt
  die Aufgabe jener Woche damit unter ihr Ziel, gehen auch ihre Extra-XP zurück (`weekly_tasks.after_revoke`). Wer sie
  danach wieder erfüllt, bekommt sie erneut. So lässt sich keine Aufgabe mit Anmelden und Abmelden erfüllen.
- Web: `frontend/src/components/tls/WeeklyTasks.jsx` (Home und Profil, Reiter Erfolge), Rechnung in
  `frontend/src/lib/weeklyTasks.js`, Verwaltung im Reiter „Wochen-Aufgaben“ unter `/admin/achievements?tab=weekly`.
  Der Ring füllt sich Bogen für Bogen nur über die Deckkraft. Der Abschluss-Moment spielt nur, wenn der Abruf die
  Aufgabe gerade gutgeschrieben hat (`just_awarded`): der Haken setzt sich über transform/opacity, die Extra-XP zählen
  mit `CountUp` hoch, und der Rang (Profilkopf bzw. Level auf Home) lädt nach und zählt vom alten XP-Stand hoch. Sonst
  steht der Haken ohne Bewegung da. Mit „Bewegung reduzieren“ steht alles sofort da.
- App: `mobile/src/components/WeeklyTasksCard.tsx` auf Start und im Profil (über dem Reiter Erfolge), Rechnung in
  `mobile/src/lib/weeklyTasks.ts` wie im Web. Die erreichten Bögen blenden ein, ein frischer Abschluss setzt den Haken
  (Deckkraft und Größe) und zählt die Extra-XP mit `CountUp` hoch; im Profil lädt danach der Rang nach. Mit „Bewegung
  reduzieren“ steht alles still. Start zeigt in der App keinen Rang, dort steht nur die Karte.

## Rahmen-Grafiken

Herkunft: Die 12 Rahmen hat der Verein THE LION SQUAD für sich erzeugt (KI-Bildwerkzeug nach eigenen Vorgaben, Farben
Schwarz, Gold, Cyan). Sie gehören zum Auftritt des Vereins und stehen nicht unter der Lizenz des Codes. Die Originale
(1024 × 1024 PNG mit Transparenz) liegen beim Betreiber, im Repository nur die verkleinerten WebP-Fassungen:

- `frontend/public/assets/loewen-rang/` und `mobile/assets/loewen-rang/`: `rang-NN-160|320|640.webp` und
  `geometry.json` (Mitte `cx`/`cy` und Radius `r` des Lochs als Anteil der Kantenlänge, `box`: wie weit die
  Grafik reicht, rund 400 Punkte der Außenkante für Effekte, Prüfsumme `v`).
- `frontend/src/lib/loewenRangRing.json`: Mitte, Radius, `box` und Prüfsumme für den Rahmen im Web.

Neu erzeugen (Pillow mit WebP):

```bash
python scripts/loewen_rang_assets.py --src <Ordner mit rang-01.png … rang-12.png>
```

Die Grafiken sind nicht genau mittig gezeichnet (bis 5 % Versatz, der Löwenkopf ragt oben ins Loch). Der Rahmen wird
deshalb so skaliert und verschoben, dass der gemessene Ring auf dem runden Foto liegt: Kantenlänge `F = P / r`,
Versatz `((0,5 − cx) · F, (0,5 − cy) · F)` bei Foto-Radius `P`. Die Prüfsumme hängt als `?v=` an der Bildadresse,
damit nach einem Austausch kein alter Rahmen aus dem 30-Tage-Cache kommt.

Wie groß das Foto in der festen Fläche wird, rechnet `frameFit` aus `box` und Ring: so groß, dass die Grafik seitlich
und unten hineinpasst; oben dürfen Krone und Schwingen bis 15 % der Fläche hinausragen (in Banner oder Hintergrund,
der Rahmen nimmt keine Klicks an). Rang 1 bekommt so 81 % der Fläche als Foto, die Ränge mit Schwingen und Strahlen bis
an beide Bildränder (9, 11, 12) knapp 50 %. Der Kopf ist bei jedem Rang gleich groß, nichts springt beim Rangwechsel,
und seitlich überdeckt kein Rahmen etwas daneben. In Listen trägt der Rahmen „Level n, Rang Name“ als zugänglichen Namen.

## Signatur je Rang (#1455)

Jeder Rang hat ein eigenes Element, das mit jedem Level im Rang mehr wird - nur im Profilkopf, nicht in Karten und
Listen. Stärke `k = (Level − erstes Level) / (letztes Level − erstes Level)`: Beim ersten Level eines Rangs glänzt nur
der Rahmen, danach kommen die Ebenen der Signatur nacheinander dazu (`SIGNATURE_LAYERS` in
`frontend/src/lib/loewenSignatur.js`). Beispiel Löwenkönig: 55 Glanz, 56 kleine Cyan-Flammen, 57 Knistern,
58 Gewitterwolken, 59 Blitze, 60 volles Sturmfeuer.

| Rang | Signatur |
| --- | --- |
| 1 Jungtier | Staub, Funkenschlag aus der Pfote |
| 2 Fährte | Pfotenspuren, ab Level 8 in Cyan |
| 3 Rudel | Glut aus dem Wappen |
| 4 Jäger | Bronzefunken, Krallenhiebe |
| 5 Silbermähne | Mondlicht, Frost, Schnee |
| 6 Goldmähne | Goldstaub-Wirbel, Goldströme |
| 7 Löwenhaupt | Feuer Orange/Gold |
| 8 Brüller | Schallwellen aus dem Maul |
| 9 Schwingen | fallende Lichtfedern |
| 10 Obsidian | Rauch, glühende Risse, Glutregen |
| 11 Sonnenlöwe | Sonnenstrahlen, Lichtblitze |
| 12 Löwenkönig | Sturmfeuer: Cyan-Flammen, Gewitter, Blitze |

Umsetzung: `LevelAvatarFrame` lädt `LoewenRangSignature.jsx` erst bei Bedarf (dynamischer Import). Zwei Leinwände um die
Fläche: hinten Licht, Nebel, Wolken und Strahlen (hinter Foto und Rahmen), vorne Funken, Flammen und Blitze - dort
bleibt der Fotokreis ausgespart, kein Effekt liegt über dem Gesicht. Partikel starten an den Außenkanten-Punkten aus
`geometry.json` (einmal je Sitzung geladen). Höchstens 240 Partikel, Pixeldichte höchstens 1,5, keine Klicks; die
Schleife läuft nur, solange die Seite sichtbar und der Kopf im Bild ist. Mit „Bewegung reduzieren“ gibt es keinen
Effekt. Farben: Schwarz, Gold, Cyan und die Materialfarben der Ränge (Stahl, Bronze, Frost hellblau, Feuer orange).

## Löwen-Rang neu (#2755)

Entwurf und Drehbuch: `docs/entwicklung/loewen-rang-2755.md` (Bauregeln mit Bildern, PR #3136). Im Web umgesetzt, die App folgt als eigenes Paket mit denselben Werten.

- **Rangfarben** (`RANK_COLORS` in `frontend/src/lib/loewenRang.js` und `mobile/src/lib/loewenRang.ts`, als `tone` in
  `rankInfo`, geprüft über `loewenRang.cases.json`): Schild und Rauten, Schmiede-Kante, Lichtring, Level-Puls und
  Ring unter 40 px. Alle mit dunkler Ziffer mindestens 4,5 : 1 (Test).
- **Ring unter 40 px:** `<LevelAvatarFrame size="ring" ringPx={32}>` zeigt keine Grafik, sondern einen geschlossenen
  Ring in Rangfarbe (8 %, mindestens 2 px) und die Level-Zahl unten rechts. Der Ring ist kein Fortschritt.
  Mit Profilbild oder Anfangsbuchstaben kommt er aus `frontend/src/components/tls/LoewenRing.jsx` (#2753) – im Kopf
  (Benutzermenü, 28 px), in der Seitenleiste der Einstellungen (38 px) und in der Chatliste bei Direktnachrichten
  (36 px). Das eigene Level liefert `/api/auth/me` als `achievement_level: {level, prestige}`, ebenso jede Antwort
  der Anmeldung (Passwort, MFA, Passkey, Google, Registrierung). Die Chatliste gibt je Direktnachricht `level` und
  `prestige` – nur, wo sie auch Name und Bild zeigt, und nie für anonymisierte Konten. Fehlt das Level, steht ein
  neutraler Ring ohne Zahl da. Achtung: `achievement_level` aus
  `/api/auth/me` ist bewusst schlank und enthält **kein** `progress` – den Fortschritt liefert nur der volle
  Level-Stand (`level_view`, z. B. öffentliches Profil oder Dashboard).
- **Rang-Aufstieg mit Schmieden:** `frontend/src/components/tls/LoewenSchmiede.jsx` (eigener Chunk, lädt erst beim
  Rangwechsel in der Verleihung), Rechnung in `frontend/src/lib/loewenSchmiede.js`, Shader in `loewenSchmiedeGL.js`.
  Dauer 1500 ms + Rang × 182 ms. Ab Rang 4 Funken, ab 7 Stoß, ab 9 Anhalten und Strahlen, Löwenkönig Buchstabe für
  Buchstabe. Ohne WebGL der CSS-Wechsel, mit „Bewegung reduzieren“ (oder „dezent“) 400 ms Überblendung. Bewegt wird
  nur über transform und opacity; Bilder werden vorher dekodiert, der Shader einmal unsichtbar vorgewärmt, die
  Leinwand hat höchstens DPR 2 und gibt am Ende ihren Kontext frei.
- **Level im Rang:** zur springenden Raute ein Puls in Rangfarbe und 6–10 Teilchen (700 ms), ruhig nur die Raute.
- **Prestige mit Wirkung** (jede Stufe behält alles von davor, am Rahmen ab 64 px):

  | Stufe | Am Rahmen | Am Namen (`PrestigeName`) |
  | --- | --- | --- |
  | 1 Sternenkranz | Sterne auf einem Bogen unten um den Rahmen (statt im Schild) | goldener Stern davor |
  | 2 Nordlicht | Nordlicht-Band dahinter | – |
  | 3 Rudelzeichen | Zeichen unten rechts (vorerst die Pfote) | Zeichen danach |
  | 4 Auftritt | – | Hell-Gold |
  | 5 Legende | Legenden-Aura | Legenden-Verlauf |

  Bewegung nur im Profilkopf (Kranz glitzert, Nordlicht wogt, Aura dreht in 20 s), mit „Bewegung reduzieren“ still.

  `PrestigeName` steht in Spielerliste, Bestenliste und Podest der Erfolge, auf dem Start und im Gruppenchat (Team,
  Turnier, Match). Die Chats liefern dafür `author.prestige` (`services/xp_view.prestige_map`, eine Abfrage). Regel wie
  beim Bild: im Turnier- und Matchchat nur bei gelistetem Profil und am eigenen Konto (die Turnierleitung sieht im
  Turnierchat alle), Zuschauer im Matchchat bekommen keins. Der Teamchat zeigt es allen Mitgliedern ohne Profil-Regel –
  ihn lesen nur Mitglieder, die einander ohnehin sehen. FAQ: „Was zeigt der Rahmen um mein
  Profilbild?“ und „Was bringt mir Prestige?“.

## Kronen der Punktewertung (#1458)

Platz 1–3 (Gold, Silber, Bronze) und die Onyx-Krone ab Level 30 sitzen klein über der Oberkante der Grafik, ohne
Dauer-Leuchten: 11,5 % der Fläche, mindestens 14 px (Profil 33 px). Die Level-30-Krone hieß früher „Obsidian“; der Name
gehört jetzt Rang 10. Die API liefert `onyx`, das Web versteht ältere Antworten mit `obsidian` weiter.
