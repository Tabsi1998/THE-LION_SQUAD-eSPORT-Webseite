# Übergabe an das KI-Team

Stand: 08.12.2026. Diese Übergabe ist für das KI-Team (Claude, Codex oder andere), das THE LION SQUAD weiterentwickelt:
Website, Verwaltung und LionsAPP. Sie ergänzt [`CLAUDE.md`](../CLAUDE.md) (Code-Regeln, Prüfen, PRs) und
[`DOCS.md`](../DOCS.md) (alle Anleitungen) und wiederholt sie nicht.

> **Das Repository ist öffentlich.** Hier stehen keine Zugangsdaten, keine Namen von Mitgliedern, keine privaten
> Pfade und keine Details zu Sicherheitslücken. Das Projektwissen des Betreibers (Entscheidungen, Verlauf, Vorlieben)
> liegt in seinem privaten Obsidian-Vault. Der Verweis darauf steht in der lokalen, nicht versionierten
> `CLAUDE.local.md`. Hier ist es nur zusammengefasst. Punkte mit **„unsicher“** bitte vor dem Handeln nachprüfen.

---

## 1. Projekt

### Zweck und Zielgruppe

Die Plattform gehört dem Verein **THE LION SQUAD - eSPORTS** (Österreich, Tirol), Adresse lionsquad.at. Sie läuft
selbst gehostet, Website und Android-App „LionsAPP“ haben dieselben Funktionen:

- **Spielbetrieb:** Turniere, Ligen, Events, Fast Lap Challenges, Teams.
- **Community:** Profile, Erfolge und Löwen-Rang, Chats, Discord-Bot.
- **Verein:** Mitgliederbereich, Sponsoren und Partner, TV- und Beamer-Ansichten.
- **Verwaltung**, angebunden an das Vereins-Dolibarr.

- **Zielgruppe:** Mitglieder, Spielerinnen und Spieler, Besucher, Helfer am Event-Tag, Sponsoren. Die
  Altersmischung ist bunt, deshalb gilt beim Datenschutz im Zweifel „privat“.
- **Ziel:** Turniere und Events laufen mit sehr wenig Personal, also ein bis zwei Helfern. Der Betreiber macht
  die Verwaltung fast allein und soll Arbeit sparen. Web und App sind gleichwertig.

### Stand (08.12.2026)

| Bereich | Stand |
| --- | --- |
| Website | Produktiv. Seit 16.10.2026 SemVer über release-please, derzeit 1.12x. |
| App | 1.7.x im offenen Test bei Google Play. Obergrenze ist 1.9.x (siehe Abschnitt 2). Ob die zuletzt gebaute AAB schon hochgeladen ist: unsicher. |
| Turniersystem | **Fertig:** vier Weiterkommen-Modi, Matchplan, TV, Fast Lap vor Ort, Generalproben und Lasttest. |
| Team-Liga (CoD, „Tiroler Liga MW4 Allmode“) | **Fertig bis zur Abnahme:** Phasen A–G laut Liga-Masterplan. Season 1 startet erst nach der Gesamtabnahme, den Termin legt der Betreiber fest. Das Zurücknehmen von Season- und Staffel-Absagen geht seit #2759/#2779. |
| Referenzen und Serien (PRL, DeSBL, TFT) | **Fertig**, mit Texterkennung (Tesseract). |
| Erfolge neu (#2739–#2743) | **Web fertig:** Medaillen und Pfad, Verleihung, Wappen und Szenen, Plaketten, Teilen-Bild und Discord. **App halb fertig:** Teil A gemergt (#2778), Teil B offen. |
| Dienstplan, Strichliste | Stufe 1–2 bzw. Stufe 1 **fertig**, Stufe 3–4 bzw. 2 **offen**. |
| Löwen-Rang neu (#2755) | **Geplant:** Demo abgenommen, Bau nach den Erfolgen. |
| Start/Profil/Einstellungen (#2753) | **Geplant**, baut auf #2755 auf. |
| Markenlinie auf der Website (#2784) | **Bestandsaufnahme fertig** ([Markenlinie](entwicklung/markenlinie.md)). Grund bleibt #0A0A0A, Gold nur aus Logo- und Werbeflächen, App-Schrift bleibt. Vorher/Nachher-Bilder für die offenen Fragen liegen in der Doku. Offen: Freigabe Schrift Asap und Türkis-Akzent, Gold-Karten (Sponsoren, Events), drei angeschnittene Löwen-Wasserzeichen. |
| Solo-Ligen (#1629) | **Geparkt.** |
| Vereinsshop (Printful, Epic #1699) | **Halb fertig:** Teile gemergt (z. B. #2795, #2796), für Besucher unsichtbar. Freigabe erst nach Printful-Konto, Steuer und Rechtstexten (#1700–#1702). Ob der Shop wieder Vorrang hat: unsicher. |
| iOS-App | **Geplant für 2027** (#2647). |
| Website 2.0 | **Erst nach dem Abbau des Issue-Rückstands.** |

Offene Arbeit: rund 250 Issues, gegliedert in Meilensteine. Das GitHub-Projekt **„LSW Roadmap“** zeigt je Issue
Stand (Idee, Geplant, In Arbeit, Abnahme, Fertig), Woche und Zieltermin.

---

## 2. Architektur

### Aufbau

| Teil | Ordner | Technik |
| --- | --- | --- |
| Backend | `backend/` | Python 3.11, FastAPI, MongoDB (`server.py`, `routes/`, `services/`, `tests/`) |
| Web | `frontend/` | React 19, Vite, Tailwind, shadcn/ui, Vitest, Playwright |
| App | `mobile/` | Expo SDK 57, React Native 0.86, Reanimated, react-native-svg, Jest/RNTL |
| Betrieb | `docker-compose*.yml`, `update.sh`, `deploy/` | Docker Compose auf Ubuntu, davor Nginx Proxy Manager und Cloudflare |
| Doku | `docs/`, `*.md` im Stamm | Handbuch für Betreiber (`docs/handbuch/`), Entwicklung (`docs/entwicklung/`) |

### Wichtige Entscheidungen und warum

- **Repo öffentlich (28.10.2026):** Ein privates Repo bräuchte rund 45.000 CI-Minuten im Monat bei 2.000 freien.
  CodeQL und Schutzregeln liefen dann ins Leere, und der Deploy per `git fetch` bräuchte Zugangsdaten. Die Lizenz
  lautet „Alle Rechte vorbehalten“.
- **Rechte nach Bereichen statt Rängen** (`services/permissions.py`). In Liga-Staffeln gilt das Liga-Recht, ein
  eigener Bereich mit Zwei-Faktor-Anmeldung.
- **Zeit:** Der Server läuft in UTC, Vereinstage sind Wiener Tage (`club_today()`, `LOCAL_TZ`). Die CI läuft in
  UTC, lokal gilt Wien.
- **Alles einstellbar:** Best-of, Fristen, Punkte usw. sind einstellbare Vorgaben je Season, Phase, Runde oder
  Spiel. Es gibt keine CoD-Werte im Code.
- **Gesamtpaket:** Jeder Umbau gilt für alle Flächen: Web, Profile, Verwaltung, App, TV, Druck, Mail/Push,
  Discord, Teilen-Karten, Handbuch. Die Flächenliste steht im Issue.
- **Verwaltung aufgeräumt:**
  - Jedes Thema hat genau einen Ort, Reiter statt langer Seiten, nichts unten anhängen.
  - Eintrage-Abläufe sind geführt und ohne Vorwissen bedienbar.
  - Keine Planungscodes in der Oberfläche.
- **Datenschutz:**
  - Empfänger von Nachrichten stimmen zu 100 %, Privates fällt nie auf öffentliche Kanäle zurück.
  - Neue Konten sind privat.
  - Der Benutzername ist immer sichtbar (#2700), Bild und Anzeigename nur bei öffentlichem Profil.
- **Dolibarr nur, wo es die bessere Quelle ist:** Mitglieder, Beiträge, Vorstand, Helferschichten. Events führt
  die Website. Das Vereinsmodul bleibt neutral.
- **Liga „wie vor der Absage“:** Absagen und Zurücknehmen stellen den Stand exakt wieder her.
  - Spieler-Fristen ruhen für die Dauer der Absage, Fristen der Leitung nicht.
  - Dafür gibt es eine einzige Regel in `services/staffel_restore_core.py`.
  - Abgesichert ist sie durch einen Invarianten-Test und Mutationen.
- **Geheime Erfolge bleiben geheim:**
  - Szenen kommen über eine neutrale `scene_id` erst nach dem Fund, jede als eigener Lazy-Chunk.
  - `yarn check:secrets` prüft nach jedem Build, dass kein Code und kein Name im Bundle steht.
  - Negativ-Erfolge geben 0 Punkte. Auch Admins sehen ungefundene Geheime nicht im Profil.
- **Teilen-Bilder:**
  - Die echten Medaillen werden lokal vorgerendert (Vite-SSR plus Chromium) und als WebP eingecheckt.
  - Pillow setzt das Bild zusammen, im Thread, höchstens zwei zugleich.
  - Ablauf in [`docs/entwicklung/erfolge-teilen-bild.md`](entwicklung/erfolge-teilen-bild.md).
- **Web und App gleich halten:**
  - `mobile/scripts/sync-badge-art.js` liest Farben, Geometrie und Abläufe aus dem Web.
  - `medalParity.test.ts` vergleicht mit den echten Web-Funktionen.
  - Web-Änderungen an diesen Dateien starten auch den App-Job (`scripts/ci-changed-areas.py`).
- **CI-Kosten sparen:**
  - Es laufen nur die Jobs der berührten Bereiche.
  - Die Backend-Tests laufen in 5 Teilen nach gemessener Dauer (`backend/tests/shard_plan.py`).
  - Die App wird lokal gebaut, nicht auf GitHub.
- **Import-Kreise sind verboten** (`test_import_cycles_unit.py`, erlaubt sind 0). Gemeinsames kommt in
  Blatt-Module.
- **Ein Uvicorn-Worker** für den SSE-Stream (Live-Updates), bewusst so.
- **Referenzen sind keine Auszeichnungen** (eigene Reiter). Externe Ligen werden nicht automatisch abgerufen,
  sondern per Einfügen oder Bilderkennung übernommen.

### Was bewusst NICHT gemacht wird

- Kein privates Repo, kein Mergen fremder PRs, keine Sicherheitsdetails in Issues oder PRs.
- Kein automatisches Deployment. Live geht es erst mit `./update.sh u` am Server (Merge ≠ Live).
- Nie gegen Produktion testen, auch nicht gegen das echte Dolibarr. Erlaubt sind nur lesende, öffentliche Abrufe.
- **Keine Mitgliedschaft bewerben:** Aufruf ist „Komm in die Community“. „Rudel“ meint nur Mitglieder, das Wort
  nie als Einladung verwenden. Nie „Verein mit Jugendlichen“ schreiben.
- „Fast Lap“ ist immer eine Challenge, nie „Fast-Lap-Abend“. Renn-Streams heißen Rennen, F1-Livestreams oder
  Sim-Racing.
- Kein Force-Push, kein `git stash` (über alle Worktrees geteilt). PR-Zweige werden per Merge von `main`
  aktualisiert.
- Webadressen nie umbenennen, sondern weiterleiten. Die App öffnet Links aus Benachrichtigungen.
- **App-Versionen höchstens 1.9.x:** 2.0.0 ist für einen kompletten App-Umbau reserviert, nie selbst
  vorschlagen. Patch-Stufen bevorzugen, kein `-beta`.
- **Website 2.0 erst nach dem Rückstand.** Bis dahin zählen die Versionen weiter (1.100+).
- **Updates:**
  - Patches gehen automatisch (Dependabot, Expo-Patches), Minor-Updates von Hand.
  - Major-Versionen und ein neues Expo-SDK nie automatisch, nur als Bericht-Issue.
- **Keine** Merge-Queue, GitHub Discussions, Wiki oder eigene Status-Seite.
- **Nicht datumsfixiert:** Tun, was sinnvoll ist, statt an Plan-Daten zu kleben. Gebremst wird nur beim Release.

---

## 3. Arbeitsweise

### Ablauf je Paket

1. **Issue anlegen:** Labels für Art, Bereich, Priorität und `skills: …`, dazu Meilenstein. Sofort auf die
   Roadmap. Für die Roadmap braucht `gh` das Projekt-Recht (`gh auth refresh -s project`).
2. **Worktree** `C:\Programmieren\lsw-<nr>` ab `origin/main` anlegen.
   - `frontend/node_modules` und `mobile/node_modules` werden als Junctions (`mklink /J`) aufs Haupt-Repo gelegt.
   - **Vor dem Entfernen** die Junctions mit `cmd /c rmdir` lösen, sonst löscht `git worktree remove` die echten
     Module.
3. **Worker-Agent baut.**
   - Commits je sichtbarer Änderung, Deutsch, Conventional Commits.
   - Commit-Nachrichten in eigene Dateien je Worker, weil das Scratchpad geteilt ist.
   - Am Ende beendet der Worker alle selbst gestarteten Server.
4. **Unabhängiges Review**, Pflicht bei Liga, Sicherheit, Datenschutz, Finanzen und Gestaltung.
   - Bei UI mit Gestaltungs-Prüfung und Bildern bei 390 und 1440 px.
   - Befunde prüfen, nicht blind übernehmen.
5. **Fix-Runden** mit Tests, die vorher rot waren. Bei Liga folgt eine Nachprüfung, bis „Bereit für PR: ja“.
   - Bewährt bei schwerer Logik: eine Grundregel samt Invarianten-Test und Mutationen statt immer neuer
     Einzelfälle.
6. **Vor dem PR:**
   - `origin/main` hereinmergen.
   - Unit- und Wächter-Tests, betroffene Flow-Tests und alle Playwright-Specs der berührten Seiten laufen lassen.
     Specs per Suche in `frontend/e2e` finden, nicht raten.
   - ESLint immer.
   - Zeit-Tests mit `TZ=UTC`.
   - Keine plattformabhängigen Golden-Werte (lokal Windows, CI Linux).
   - Neue Funktionen am echten Zusammenbau testen, mit Gegenprobe.
7. **PR schreiben.**
   - Der Titel folgt Conventional Commits, der Rest ist Deutsch.
   - Im Text steht `Closes #N`.
   - Dazu ein Block `BEGIN_COMMIT_OVERRIDE … END_COMMIT_OVERRIDE`. Er enthält eine Zeile je sichtbarer Änderung,
     daraus entsteht der Website-Changelog.
   - Danach **Auto-Merge (squash)**.
   - **Ausnahme:** Den Website-Release-PR („Website X.Y.Z veröffentlichen“) mergt nur der Betreiber, bewusst und
     gesammelt.
8. **Nach dem Merge:**
   - Worktree und Branch aufräumen.
   - Roadmap auf „Fertig“ setzen. Ein Issue, das ohne `Closes` erledigt wurde, selbst schließen.
   - Bereite PRs gegen das neue `main` nachprüfen („Grün kann veraltet sein“).
   - Entscheidungen und Stand im Vault festhalten.

### Agenten und Modelle

- **Höchstens 2 Agenten gleichzeitig**, Worker und Prüfer zusammengezählt. Mehr nur auf ausdrückliche Ansage des
  Betreibers. Bei zwei Workern arbeitet einer am Liga-Plan, einer an einem älteren Rückstands-Issue.
- **Modelle:**
  - Haiku bzw. Sonnet für Mechanisches, Doku und kleine UI-Texte.
  - Opus als Standard.
  - Fable nur für schwere Logik: Zustandsautomaten, Veto, Check-in, Regelwerk-Versionen, Saisonabschluss,
    Fristen.
- **Agenten-Typen** `savvy-light`, `-medium`, `-heavy`, `-fable` (Plugin savvy-flow).

### Skills (in jedem Worker-Auftrag nennen; die `skills:`-Labels am Issue geben sie vor)

| Gebiet | Skills |
| --- | --- |
| Code | `fabian-entwicklung` (Workflow des Betreibers), `karpathy-guidelines`, `test-driven-development`, `verification-before-completion`, `systematic-debugging`, `receiving-code-review` |
| Design und Animation | `impeccable`, `animate` (Web) bzw. `animate-expo` (App), `emil-design-eng`, `motion-framer`, `break-ui`, `mobile-native` |
| App | `react-native-best-practices`, Release-Skill `lsw-app-release` |
| Sicherheit und Abhängigkeiten | `differential-review`, `semgrep`, `sharp-edges`, `supply-chain-risk-auditor`, `fp-check` |
| Backend und Daten | `fastapi`, `mongodb-schema-design`, `mongodb-query-optimizer`, `deprecation-and-migration` |
| Texte | `vermenschlichen` |
| Tests und Parallelarbeit | `webapp-testing`, `using-git-worktrees`, `dispatching-parallel-agents` |

Nicht mehr verwenden (archiviert seit 05.11.2026): gsap-scrolltrigger, lottie-animations, animation-vocabulary,
improve-animations, apple-design, subagent-driven-development und andere. Marketing-Skills gehören nur in
Marketing-Sitzungen.

### Werkzeuge, Plugins, MCP-Server

| Werkzeug | Wofür |
| --- | --- |
| `gh` (GitHub CLI) | Issues, PRs, Checks, Releases, Roadmap |
| `scripts/local_check.py` | alle CI-Jobs lokal |
| Playwright aus `frontend/node_modules` | Headless-Bilder, Bildraten-Messung von Animationen |
| Claude-Artefakte | private Demo-Seiten zum Abnehmen durch den Betreiber |
| Eingebauter Browser bzw. Claude in Chrome | Demos und öffentliche Seiten ansehen |
| Codex-Plugin (`codex-companion.mjs`, Agent `codex:codex-rescue`) | Review und Analysen (Abschnitt 4) |
| Mods (context-bar, usage-meter, blast-radius, mission-control, savvy-progress u. a.) | Anzeige und Schutz in Claude Code. `blast-radius` sperrt Force-Push. Unter Windows nur teilweise nutzbar. |

---

## 4. Codex

### Wofür Codex eingesetzt wurde

- **Prüfer** (Hauptrolle seit 12.10.2026): Claude programmiert und lässt die Tests laufen. Codex prüft den ganzen
  Branch gegen `main`, nur lesend, vor `gh pr ready`. Eine Prüfung je PR, nicht je Commit. Reine Doku-, Tippfehler-
  und Versions-PRs gehen ohne Codex; das steht dann im PR.
- **Analysen:** schwere Rekonstruktionen und Audits, z. B. Stabilisierungs-Nachweise, Dolibarr-Abgleich und eine
  Gesamtprüfung über 10 Themen. Hängt Claude nach zwei Anläufen fest, kommt Codex als zweiter Diagnose-Lauf.
- **Design:** Nur die **12 Löwen-Rang-Rahmen** (Profilbild-Rahmen) wurden mit Codex und dessen Bild-Werkzeug
  erzeugt. Thema „Löwe, hand-gemalte Game-Art wie bei LoL/Valorant“, festgelegt am 12.10.2026. Die übrigen
  Design-Entwürfe, also UI, Animationen und Demos, kamen von Claude als Artefakt-Demos. Ob sonst Design an Codex
  ging: unsicher.

### Prompts und Vorgaben

- **Review:** `node "$CODEX" adversarial-review --wait --base main "Issue #<nr>: <Ziel>. Prüfe Logikfehler, Randfälle,
  fehlende Tests, Sicherheit."`. Große Änderungen laufen im Hintergrund, das Ergebnis kommt per `result`.
- **Aufgaben:** Codex-Läufe gehen über `codex-companion.mjs task` (mit `--write`, wenn Dateien entstehen sollen).
  Direktes `codex exec` nur mit `--sandbox read-only`, einer Prompt-Datei und `< NUL`.
- **Inhalt des Auftrags:** Er nennt, was das Issue verlangt und wo die Risiken liegen. Codex schickt Code an
  OpenAI, deshalb liegen im Repo keine Geheimnisse.
- **Bild-Prompt für die Rang-Rahmen:**
  - Er besteht aus einem Grund-Prompt plus einem Rang-Prompt.
  - Grund-Prompt: kreisrunder Rahmen, 1024×1024, transparent, Loch genau 512 px, premium Game-Art, glatte Kanten,
    keine Schrift.
  - **Achtung:** Der alte Grund-Prompt nennt Gold #FFD700 und Cyan #29B6E8. Beides ist durch die Markenlinie
    überholt (Abschnitt 5).

### Was gut lief und was nachgearbeitet werden musste

- **Gut:** Codex fand regelmäßig echte Fehler, typisch waren 2–5 Runden je PR. Beispiele:
  - fehlende Bremse bei Anmeldungen
  - Race Conditions
  - fehlende Sperren bei Weiterkommen-Modi, Check-in und Regelwerk-Einfrieren
- **Nacharbeit:**
  - Codex lag mehrfach falsch, deshalb muss jede Fundstelle selbst nachgelesen werden.
  - Die Rahmenbilder waren nicht mittig (bis 5 % Versatz) und hatten verschiedene Lochradien. Die Lösung war ein
    Kreis-Fit je Bild.
  - Rang 11 und 12 wurden größer bzw. prächtiger neu erzeugt.
  - Der erste Bild-Lauf hing, weil stdin offen war. Seitdem gilt: **nie mit offenem stdin**.
- **Grenze:** Prüfen ohne Abnahme am echten Zusammenbau reicht nicht (siehe „Echt verdrahtet prüfen“ in Abschnitt 3).
- **Stolperfalle:** Verwaiste `app-server-broker.mjs`-Prozesse sperren Worktrees. Prozess beenden, dann den
  Worktree per `\\?\`-Pfad löschen und `git worktree prune`.

### Guthaben

- Das Codex-Guthaben war mehrfach aufgebraucht. Dann prüft ein unabhängiger Claude-Prüfer mit frischem Kontext:
  nur lesend, ohne die Schlüsse des Bauenden, Ausgabe „ERGEBNIS: OK/ÄNDERUNGEN NÖTIG“.
- Kleine Diffs gehen an Codex, große gleich an den Claude-Prüfer. Höchstens 3 parallele Läufe.
- Der Codex-Zugang endet voraussichtlich im Jänner 2027. Ob es einen Ersatz gibt: unsicher, das entscheidet der
  Betreiber.
- In der Erfolge-, Liga- und CI-Arbeit vom 01.–08.12.2026 liefen alle Reviews über Claude-Prüfer.

---

## 5. Design

### Markenlinie (verbindlich seit 02.12.2026)

Die Markenlinie „Design C“ liegt in der Marketing-Ablage des Betreibers (Nextcloud, „THE LION SQUAD - eSPORTS
Social Media & Marketing/02 Marke/Markenlinie.md“). Sie gilt für Stream, Social Media, Discord, Stream Deck, Druck
und Hintergründe und hat Vorrang vor allen älteren Angaben.

| Was | Wert |
| --- | --- |
| Vereinsname | exakt **„THE LION SQUAD - eSPORTS“** (normaler Bindestrich mit Leerzeichen, keine Kurzform, keine Emojis). Lässt eine Plattform das nicht zu: `eSPORTS` → `eSports` → `Esports` → `esports`, nie weglassen. Im Fließtext darf „THE LION SQUAD“ stehen. |
| Grund | Anthrazit **#16191D**, nach unten leicht dunkler (#16191D → #101215) |
| Glasflächen | Weiß 5 % gefüllt, Rand Weiß 12 %, kleiner Radius; dunklere Felder #1F2328 |
| Akzent | Türkis **#23AAE1** nur für Schlüsselwörter, Links, Zahlen-Akzente, Linien, Kanten und den Lichtschein (radial, 18–22 %). **Keine Türkisflächen.** |
| Gold | **Kein Gold** in der Marke |
| Tirol | Berglinien als Tiroler Silhouette, 1–2 feine Linien, Blaugrau 30–55 %, Nebel sehr zurückhaltend |
| Schrift | **Asap** für Texte (Überschriften 600–700, Fließtext 400–500), **Rajdhani** 600/700 nur für Zahlen. Unbounded und Outfit nicht mehr verwenden. |
| Logo | Hauptzeichen ist das offizielle weiße Quer-Logo (Website-Fassung, türkise Wortmarke). Den Schriftzug nie nachbauen oder ersetzen. Die Wortmarke #27AAE1 wird beim Rendern auf #23AAE1 umgefärbt, nur in Kopien. |
| Löwe | weiß, **immer vollständig, nie angeschnitten**, groß. Ton-in-Ton-Kontur (5–7 %) nur auf großen, ruhigen Flächen |
| Druck | PDF/X-4, CMYK, ISO Coated v2 300 %. Türkis = C73 M13 Y0 K0. Verläufe mit feinem Korn gegen Banding. Bei großen dunklen Flächen auf PVC vorher ein Muster. |
| Bewegung (Stream) | ein Lichtstreif wandert langsam, Nebel zieht, nichts lenkt ab. Im Druck alles statisch. |

### Stand im Code (#2784: Schrift und Türkis-Akzent offen, Flächen bleiben)

| Was | Wert im Code | Ort |
| --- | --- | --- |
| Vereinsfarbe | Rolle `brand` = #23AAE1, `--tls-brand-rgb: 35 170 225` | `frontend/src/styles/system.css`, Tailwind, `backend/services/brand_colors.py` |
| Flächen | `--tls-surface-0..3`: #0A0A0A, #121214, #18181C, #1F1F24 – **bleiben so (Variante A, 17.12.2026)**, nicht auf #16191D umstellen | `system.css` |
| Farb-Rollen | live #FF3B30, warn #FF9F43, ok #1FD08E, honor #FFD700, event #9F7AEA, quiet #8E8E99 | [`docs/entwicklung/design-system.md`](entwicklung/design-system.md) |
| Schriften | Bühne Unbounded, Text Outfit, Zahlen Rajdhani | `system.css` |
| Rundungen | `--radius`, Tailwind `lg`/`md`/`sm` davon abgeleitet. Konkrete Pixelwerte der Markenlinie: unsicher | `tailwind.config.js` |
| Bewegung | 150 ms (Drücken), 240 ms (Hover, Einblenden), 420 ms (Bühne), 900 ms Hochzählen, 840 ms Aufleuchten | `lib/motion.js`, `index.css` |

- **Gold auf der Website (entschieden 07.12.2026):** Gold kommt nur aus Logo- und Werbeflächen. Als Rolle `honor`
  (Platz 1, Mitgliedschaft, Rang-Rahmen) bleibt es. Offen: ob die Sponsorenseite als Werbefläche gilt
  ([Markenlinie](entwicklung/markenlinie.md)).

### Design-Regeln für die Website

- Farben nur über Rollen (`text-brand`, `var(--tls-…)`), nie als Hexwert. Wächter-Tests schlagen sonst an.
- Kontrast mindestens 4,5:1. Hinweistexte nicht dunkler als `text-white/60`.
- Animationen:
  - nur über `transform` und `opacity`, nur solange sichtbar
  - bei „Bewegung reduzieren“ sanft statt gar nicht
  - kein Weichzeichner, `drop-shadow` oder Mischmodus an bewegten Ebenen
- **„Liebe zum Detail“-Runde** bei jeder Animation: Anheben, Nachzeichnen, Aufleuchten, Hochzählen, Staffelung
  40–80 ms. Die App bekommt zusätzlich Springs und gezielte Vibration. Der Stil ist elegant, nicht verspielt.
- **Erfolge (Stand Web):**
  - Medaillen je Material (Holz bis Diamant) ohne Rang-Kerben am Rand. Die Stufe steht nur als Material
    („Gold“, nicht „Gold V“).
  - Legendär zeigt keinen Schriftzug, sondern eigenes Wappen, drehenden Lichtpunkt-Rahmen und den Namen im
    Flammen-Verlauf.
  - Geheime Erfolge haben eine eigene Szene. Ungefundene erscheinen als Siegel mit „???“, Tipp und
    Finder-Anteil, nur im eigenen Profil.
  - Negativ-Erfolge sind Blechplaketten mit eigener lustiger Szene.
  - Code: `frontend/src/components/achievements/`. Handbuch: [`docs/handbuch/erfolge.md`](handbuch/erfolge.md).
- **Demos zum Abnehmen:**
  - Der Betreiber nimmt Designs an privaten Claude-Artefakten ab: Erfolge-Demo, Löwen-Rang-Demo.
  - Der Quellcode liegt lokal unter `C:\Programmieren\lsw-demos\`, die Löwen-Rang-Quellbilder unter
    `C:\Programmieren\lsw-art\`.
  - Rang-Aufstieg laut abgenommener Demo:
    - WebGL-Schmieden von unten nach oben mit glühender Kante in Rangfarbe
    - Dauer 1500 ms + Rang × 182 ms
    - 60 Bilder/s gemessen

### Wo Dateien liegen

- Website-Design: `frontend/src/styles/system.css`, `frontend/src/index.css` (`tls-*`), `tailwind.config.js`.
- Löwen-Rang: `frontend/public/assets/loewen-rang/`, Doku in [`docs/LOEWEN_RANG.md`](LOEWEN_RANG.md).
- Marke, Logos und Schriften: in der Marketing-Ablage des Betreibers, `02 Marke/` mit `Logos/` und
  `Schriften/Asap-Variable.ttf`.
- **Discord-Vorlagen:** Vorlagen-Bibliothek der Marketing-Ablage (`DISCORD.md`, `discord/embeds/*.json`). Sie
  enthält Server-Icon, Banner, Einladung, Willkommen, Rollensymbole, Kanal-Header und fünf Webhook-Embeds.
  - Dazu das lokale Repo `C:\Programmieren\lionsquad-discord-design` mit `design-paket/`, `upload-paket/` und
    `design-raenge/`.
  - Webhook-URLs sind Geheimnisse und werden nie gespeichert.
- **Druck:** Event-Druck kommt aus der Website (#2781). Von Hand entstehen nur Rollup, Banner und Sticker, ohne
  Fotos. QR-Codes zeigen auf die Linktree-Seite („Alle Links“).

---

## 6. Eigenheiten

### Windows und Shell

- PowerShell 5.1 ist die Hauptshell, Git Bash läuft nebenher.
- Deutsche Anführungszeichen („…“) und Zeichen außerhalb von cp1252 brechen Kommandozeilen bzw. Heredocs.
  - Texte deshalb mit dem Write-Tool in Dateien schreiben.
  - An `git`/`gh` per `--body-file` oder Python-`subprocess` übergeben (`python -I -X utf8`).
- Dateien mit `[IO.File]::AppendAllText(…, UTF8 ohne BOM)` anhängen. Python-`write_text` schreibt CRLF.
- Git Bash und Docker: `MSYS_NO_PATHCONV=1` setzen, Windows-Pfade verwenden.
- Check-Befehle nie in eine Pipe mit `&& git commit` hängen.
- Jest-Cache unter `%TEMP%\jest` bei EPERM löschen. Einzelne Backend-Tests wackeln unter Windows (WinError 32),
  in der Linux-CI nicht.

### Lokales Testen

- Für das Backend gibt es eine venv außerhalb des Repos (Pfad beim Betreiber erfragen).
- Umgebung für Tests: `APP_ENV=test DISABLE_SCHEDULER=true MONGO_URL=mongodb://127.0.0.1:27017 DB_NAME=tls_ci TZ=UTC`.
- Tests laden die App nur über `flow_harness.load_application()`.
- **MongoDB:**
  - Lokal läuft meist kein MongoDB, dann nutzen die Flow-Tests mongomock.
  - mongomock prüft keine Unique-Indizes und sortiert anders als echtes MongoDB. Listen ohne `sort` deshalb nie
    nach Reihenfolge vergleichen.
  - Gegen echtes MongoDB prüft erst die CI.
- **Parallele Checks:** je Ordner ein eigener `E2E_PORT` und `E2E_ISOLATED=1`, höchstens zwei Checks
  gleichzeitig.
- **Abnahme auf dem lokalen Docker-Server:** [`docs/entwicklung/abnahme-lokal.md`](entwicklung/abnahme-lokal.md).
  Den Abnahme-Stand des Betreibers (`lsw-abnahme`, Port 23000) und seine Container nie anfassen.

### Spielen und Stream gehen vor

- Solange `cod.exe` läuft, keine Fenster-Tests, Emulatoren, sichtbaren Browser und kein Docker starten. Vorher
  `tasklist` prüfen.
- Während dieser Zeit gedrosselt arbeiten: pytest `-n 2`, Playwright `--workers=1`.
- Vor Eingriffen an OBS, Stream Deck oder Wave Link erst prüfen, ob ein Stream live ist. Ist er live: nichts
  anfassen.

### Docker

- Docker bzw. WSL nie herunterfahren, außer zur Behebung der folgenden Störung.
- Startet Docker Desktop wegen hängender `.sock.stale` nicht:
  1. Docker-Prozesse beenden.
  2. `wsl --shutdown`.
  3. `%LOCALAPPDATA%\Docker\run` und `%LOCALAPPDATA%\docker-secrets-engine` umbenennen. Die `.alt`-Ordner nie
     ohne OK löschen.
- Ein liegengebliebener Stack `tls-local-check` blockiert den Container-Smoke. Abhilfe:
  `docker compose -p tls-local-check down --volumes --remove-orphans`.

### Nextcloud und Vault

- Vault und Marketing-Ablage liegen in der Nextcloud des Betreibers.
- Im Vault nichts löschen, umbenennen oder überschreiben ohne Rückfrage, nichts in `.obsidian/` ändern, keine
  Zugangsdaten.
- „LSW Stand“ wird nur ergänzt. Liga-Entscheidungen bekommen nur neue Zeilen.

### Testgeräte

- **Android-Emulator:** x86, Debug-Build gegen den lokalen Abnahme-Server, nie die Release-App gegen Produktion.
  Vor Checks beenden (`adb emu kill`).
- **Handy-Abnahmen** macht der Betreiber. Prüfliste: [`docs/entwicklung/geraete-pruefliste.md`](entwicklung/geraete-pruefliste.md).
  Ob Animationen flüssig laufen, zeigt nur ein echter Android-Release-Build.
- **iOS:** 2027 als Verein (D-U-N-S im Jänner), Bau über EAS-Cloud ohne Mac.

### Release

**Website**

1. release-please sammelt einen Release-PR. Der Betreiber mergt ihn bewusst, gebündelt.
2. Vorher zeigt die KI die Liste der Änderungen.
3. Danach entstehen Tag, Release und `CHANGELOG.md`.
4. Live geht es mit `./update.sh u` am Server.

Das Token für release-please läuft ab, erneuern muss es der Betreiber.

**App** (Skill `lsw-app-release`, [`mobile/RELEASES.md`](../mobile/RELEASES.md))

1. Versions-PR mit Changelog und „Was ist neu“.
2. Nach dem Merge baut **die KI** in `mobile/` mit `npm run release:local -- --aab`: erst `--check`, dann
   `--dry-run`, dann echt.
3. Das Skript legt das GitHub-Release `mobile-v<ver>-build<N>` an. Die KI prüft APK, AAB und Prüfsummen.
4. Dazu kommt ein Google-Play-Text zum Kopieren: Punkte untereinander, höchstens 500 Zeichen.
5. Upload in die Play Console und Freigabe für die Produktion macht der Betreiber.

Signierdaten liegen nur unter `%USERPROFILE%\.lionsapp-release`. `signing.json` wird **nie** gelesen oder
ausgegeben.

### Cloudflare

- `/api/static/uploads/…` wird 30 Tage gecacht. Kaputte Antworten bleiben nach einem Server-Fix an der Kante.
- Prüfen mit `curl -D -` (`cf-cache-status`, `Age`). Das Leeren („Purge“) macht der Betreiber.
- Uploads über 100 MB laufen über einen Upload-Host ohne Cloudflare.

### CI-Fallen

- **CodeQL** blockiert schon bei Warnungen. Typische Fälle:
  - Log-Injection: nur über `log_safe` loggen
  - `js/file-system-race`: nicht vorher mit `existsSync` prüfen, sondern lesen und den Fehler fangen
  - ungenutzte Re-Exporte: in `__all__` ausweisen
  - verschachtelte Regex-Quantoren
- **Prüftor (Kontrast/a11y):** Bekannte Befunde stehen in `frontend/e2e/prueftor-bekannt.json`. Umbenannte
  Einträge brauchen die Zeile `Prüftor-Ausnahme <prüfung>: <Begründung>` im PR-Text.
- **Audits:** Neue Sicherheitshinweise können über Nacht alle PRs blockieren. Abhilfe ist ein gezieltes
  Lockfile-Update. Bau-Werkzeuge, die erst ein neues Expo behebt, kommen befristet in
  `mobile/scripts/security-audit-allowlist.json`.
- **Gitleaks:** Erfundene Testwerte kurz halten oder in `.gitleaks.toml` aufnehmen.

---

## 7. Offene Punkte

### Als Nächstes

1. **Website-Release mit Migration 24** (Jahressieger rückwirkend, fehlende XP für Gründungsmitglieder), dann
   `update.sh`. Ob das Release schon live ist: unsicher.
2. **App:**
   - Liegt eine gebaute AAB noch nicht in Play, hochladen.
   - **App Stufe 4 Teil B (#2742):** Wappen, geheime Szenen, Siegel und Plaketten in der App. Einhängestellen
     sind vorbereitet (`registerBadgeScene`, `registerTapScene`). Signal und Motiv der Tastenfolge sind seit #3012
     neutral benannt; `check:secrets` kennt dafür keine Ausnahme mehr.
   - Weitere offene App-Themen: Schichten in „Mein Dienst“, Gast-Teams, Standort-Pläne.
3. **Silvester-Event-Funktionen (31.12.2026)** sollen bis Mitte Dezember auf dem Server sein (#2612–#2616,
   #2636). Stand: unsicher, im Verlauf prüfen.
4. **Löwen-Rang neu (#2755)**, danach **Start/Profil/Einstellungen (#2753)**.
5. **Markenlinie auf der Website (#2784):**
   1. Bestandsaufnahme: fertig ([Markenlinie](entwicklung/markenlinie.md)), Vorher/Nachher-Bilder für die offenen Fragen liegen dort; Team-Seite, Ausweis und TV fehlen.
   2. Freigabe durch den Betreiber: Grund bleibt, Gold nur aus Logo/Werbung, App-Schrift bleibt. Offen: Asap und
      Türkis-Akzent auf der Website.
   3. Umstellung nach Freigabe: Asap für Web und Verwaltung, dann TV, dann Teilen-Bilder.
   - Dazu Favicon sowie Hilfe-, Doku- und README-Bilder in der neuen Farbe (#2733).
6. **Aus der Social-Media-Übergabe:**
   - #2783 Sponsoren-Haken „Im Stream zeigen“ (Migration aus `show_on_tv`)
   - #2785 Discord-Nachrichten aus einer Stelle im Vereinsstil (noch rund 20 Stellen mit #29B6E8)
   - #2781 Druck-PDFs aus Events
7. **Vereinsname überall exakt (#2773):** Beim Aussteller der Zwei-Faktor-Anmeldung vorher fragen. Dazu die
   übrigen Teilen-Bilder im Thread zeichnen.
8. **Dienstplan Stufe 3–4, Strichliste Stufe 2 (#2633), Sponsor-Bericht (#2723), Google Wallet (#2692).**
9. **Liga:**
   - #2567, #2539, #2610
   - Betriebsfreigabe #1632 (Backup/Restore, echter Versand)
   - Datenschutztext für externe Teilnehmer vor einer öffentlichen Liga
10. **Rückstand abbauen** nach der Ausmist-Seite („behalten/später/weg“), ältere Issues zuerst. Beispiele:
    - #1596 Rest
    - Handbuch-Kapitel #1425–#1435
    - angeheftete Erfolge per Tastatur sortieren (#2767)
11. **Shop (#1699), Solo-Ligen (#1629), Website 2.0:** erst nach Freigabe bzw. Rückstand.

### Bekannte Schwächen

- `sceneProps.test.jsx` läuft im vollen Vitest-Lauf unter Last manchmal in die 5-Sekunden-Grenze, einzeln ist er
  grün.
- Das Start-JS liegt leicht über dem Ziel, aber unter der Grenze. Beim Start-CSS ist nur noch wenig Luft.
- Der Saison-MVP zeigt auf dem Band einen Stern statt der Jahreszahl, solange beim Vergeben keine Saison
  mitgegeben wird.
- Die App misst die Sichtbarkeit bewegter Medaillen nur einmal je Sekunde.
- Nicht-lateinische Zeichen in PDFs: Ein Folge-Issue fehlt noch.
- Es gibt einen Sicherheits-Backlog. Seine Details stehen bewusst nur im Vault des Betreibers, nie in Issues.

### Ideen

- Eine 404-Seite im Pacman-Stil, nur theoretisch.
- Startseite mit Löwen-Rahmen, „Zu tun“ und Terminen (#2753).

---

## 8. Was nur der Betreiber tun oder entscheiden kann

- **Mergen und Ausrollen:** Release-PRs von Website und App mergen, entscheiden, wann ein Release live geht,
  `./update.sh u` am Server ausführen.
- **Play Console:** AAB hochladen, Produktion freigeben, Store-Texte und Prüfer-Anleitung pflegen.
- **Konten, Verträge, Geld:**
  - Apple-Entwicklerkonto und D-U-N-S, Printful, Steuerfragen, Google-Wallet-Aussteller
  - Cloudflare (Cache leeren), GitHub-Einstellungen und Tokens
  - Dolibarr-Rechte, Discord-Server und -Rollen, Firebase
  - Signierschlüssel der App
  - Nichts mit Geld bewegen, keine Zugangsdaten eingeben.
- **Fachliche Freigaben:**
  - Regelwerk, Spielregeln und Sperrdauern der Liga
  - Termin von Season 1, Season oder Staffel zurücknehmen
  - Datenschutz- und Rechtstexte (rechtlich prüfen lassen)
  - Tipps und Szenen geheimer Erfolge
  - Wortlaut öffentlicher Texte, Designs und Demos
  - Umstellung auf die Markenlinie
- **Technische Entscheidungen:**
  - Datenbank-Migrationen ab Nr. 22, nur nach Absprache
  - neue sichtbare Verhaltensänderungen
  - Agenten-Limit
  - ob und womit nach Jänner 2027 Codex ersetzt wird
- **Prioritäten:** Reihenfolge der Meilensteine und welches Projekt Vorrang hat.
- **Vor Ort und am Gerät:** Handy-Abnahmen und Tests am echten Gerät, Turnierleitung bei Events, WLAN und
  Hardware vor Ort.

Im Zweifel: erst fragen, dann handeln. Die Rückfragen bündeln und je Frage eine Empfehlung mitgeben.
