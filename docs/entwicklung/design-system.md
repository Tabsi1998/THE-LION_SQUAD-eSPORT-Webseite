# Design-System: Bewegung, Wischleisten, Puls, Zustands-Schilder

Kurz für spätere Arbeiten an der Website (#1969). Farben stehen als Rollen in `frontend/src/styles/system.css`
(Wächter: `lib/categoryColors.test.js`), Bewegung in `frontend/src/lib/motion.js` und `frontend/src/index.css`
(Wächter: `lib/motion.test.js`).

## Bewegung

### Werte (Tokens)

Eine Stelle für alles – JS und CSS werden vom Test gleich gehalten:

| Wert | JS (`lib/motion.js`) | CSS (`index.css`) | Wofür |
|---|---|---|---|
| 150 / 240 / 420 ms | `MOTION.fast/mid/slow` | `--tls-motion-fast/-mid/-slow` | Rückmeldung, Zustandswechsel, größere Wege |
| Kurve | `MOTION.ease` | `--tls-ease` | Ein- und Ausblenden |
| 900 ms | `MICRO.count` | `--tls-motion-count` | Hochzählen (ease-out) |
| 25 ms | `MICRO.countStagger` | – | Versatz je Zeile beim Hochzählen in Tabellen |
| 50 ms, 12 Einträge | `MICRO.stagger`, `MICRO.staggerMax` | `--tls-stagger-step` | Gestaffeltes Erscheinen |
| 840 ms | `MICRO.glow` | `--tls-motion-glow` | Kurzes Aufleuchten |

„Bewegung reduzieren“ stellt im CSS alle Dauern auf 0 und `--tls-motion-on` auf 0; die Bausteine fragen zusätzlich
`motionAllowed()` und zeigen sofort den Endwert.

### Bausteine (`components/tls/motion/`)

- **`CountUp`** – der eine Baustein zum Hochzählen (Zahlen, Zeiten „1:28,783“, Abstände „+0,359“). Zählt beim ersten
  Sichtbarwerden von null oder vom alten Wert (`from`), feste Ziffernbreite, Screenreader hören nur den Endwert.
  Eine Zahl als Wert nimmt `format` (etwa `formatCount` aus `lib/countUp.js` für „1.234“). Neuer `playKey` spielt neu
  ab (Reiterwechsel). Beim Live-Nachladen zählt nichts neu, der geänderte Wert leuchtet einmal auf (`flash`, abschaltbar,
  wenn die Zeile schon hervorgehoben wird). Ohne `matchMedia` (Tests) steht der Wert sofort. `LapTime` (Fast Lap) ist
  nur eine dünne Hülle darum – es gibt keine zweite Zähl-Schleife (Wächter in `motionBlocks.test.jsx`).
- **`StaggerIn`** – Liste oder Tabelle (`as="ul"`, `"tbody"` …) steigt beim ersten Sichtbarwerden gestaffelt auf, nur
  die ersten zwölf Einträge; danach ist Ruhe, neue Einträge stehen ohne Bewegung da.
- **`Glow`** – einmal aufleuchten: `active` beim ersten Zeichnen (mit `delay`), `trigger` bei jeder Änderung danach.
  Farben über `tone`: brand, honor, ok, pole, fastest. Bewegt wird nur die Deckkraft eines Scheins.
- **`Press`** – Karten heben sich unter der Maus um 2 px und geben beim Drücken nach (97 %); `lift={false}` für Chips.
  Knöpfe (`tls-btn`) haben das schon.

### Mikro-Rückmeldung (#1680)

Kleine Antworten auf eine Handlung – im Web in `components/tls/motion/`, in der App gleichnamig in
`mobile/src/components/motion/`. Alle spielen nur bei einer **Änderung**, nie beim ersten Zeichnen und nie für einen
leeren Wert (`useReplay`). Knopf gibt nach: `tls-btn` bzw. `Press`; Zahlen zählen hoch: `CountUp`.

| Baustein | Anstoß | Bewegung | App-Vibration (`haptic`) |
|---|---|---|---|
| `SavedCheck` | `trigger` (z. B. Zeit des Speicherns) oder `saved` an | Kreis blendet ein (240 ms), Haken zeichnet sich (150 ms versetzt) | Erfolg |
| `LikePop` | `active` springt auf an | einmal auf 118 % und zurück (420 ms) | leichter Stoß |
| `Shake` | `trigger` meldet einen Fehler (Text, Zähler) | ±4 px, dreimal hin und her (420 ms) | Fehler |

- Bewegt wird nur `transform` und `opacity`; der Haken zeichnet sich über seinen Strich (`stroke-dashoffset`).
- „Bewegung reduzieren“: sofort der Endzustand – Haken sichtbar, Like nur in seiner Farbe, Fehler nur rot umrandet.
  Die Farben setzt der Inhalt selbst.
- Vibration nur über `lib/vibration` (`tapFeedback`, `successFeedback`, `errorFeedback`): Schalter „Vibration“ in den
  Einstellungen, das Handy entscheidet über seine eigene Einstellung. Sie bleibt auch bei „Bewegung reduzieren“.
- `SavedCheck` sagt Screenreadern bei jedem Speichern „Gespeichert“ an (`label`; im Web über eine Live-Region, deren
  Text je Runde neu eingesetzt wird, in der App über `announceForAccessibility` – auch unter iOS). Ein Anstoß, während
  `saved` aus ist, spielt nichts, auch nicht, wenn der Haken danach erscheint. Derselbe Fehler noch einmal: zwischendurch
  leeren oder einen Zähler als `trigger` nehmen (0 zählt als leer).
- `LikePop` mit `haptic` gibt selbst den leichten Stoß. Liegt er in einem `Press` mit eigenem `haptic`, nur eines von
  beiden einschalten, sonst vibriert es doppelt.
- Im Einsatz: Haken nach dem Speichern der Schicht-Wünsche (Web) und des Profils (App), Schütteln des Passwortfelds nach
  einer abgelehnten Anmeldung (Web und App). Einen Like-Knopf gibt es noch nirgends – `LikePop` wartet auf den ersten.

### Wann einsetzen

- Zahlen, die etwas erzählen (Punkte, Plätze, Zeiten, Kennzahlen) – nicht in Formularen und kaum in der Verwaltung.
- Listen beim ersten Auftritt, nicht bei jedem Filtern.
- Live-Daten: nie neu zählen, höchstens die Änderung kurz hervorheben.
- Nur `transform`, `opacity` und Text bewegen. 60 Zeilen bleiben flüssig: `CountUp` schreibt die Zwischenstände
  direkt in den Text, ohne React-Durchlauf je Bild.

### Seitenübergänge (#1073, #1678)

- **Web** (`lib/viewTransition.js`, `components/tls/ViewTransitions.jsx`): Ein Klick auf einen Link der Seite läuft
  über die View Transitions des Browsers – der Inhalt gleitet ein kurzes Stück (12 px) und blendet über, Kopf und
  untere Leiste stehen still. Geht der Weg nach oben (`/tournaments/x` → `/tournaments`), läuft es
  rückwärts. Ohne View Transitions oder mit „Bewegung reduzieren“ blendet der Inhalt nur
  kurz ein (`.tls-route`). Browser-Zurück, Weiterleitungen und der Admin bleiben ohne Übergang.
- **Geteiltes Element:** Trägt der angeklickte Link ein Element mit `data-vt-morph="<schlüssel>"` und die neue Seite
  eines mit demselben Schlüssel, wächst das eine ins andere (`tournament-<slug>`: Karte → Turnierkopf,
  `player-<username>`: Spielerbild → Profilbild). Die Seite wartet bis zu 400 ms auf das Ziel (die Daten
  kommen erst nach dem Wechsel), fehlt es dann noch, bleibt es beim Überblenden. Je Seite einen Schlüssel nur einmal
  vergeben. Ein neuer Klick mitten im Übergang bricht ihn sauber ab. Abnahme: `e2e/page-transitions.spec.js` (beide
  Wege, mit `SHOT_DIR=…` je ein Bild).
- **App** (`mobile/src/navigation/transitions.ts`): Unterseiten gleiten von rechts herein, Zurück läuft dieselbe Bahn
  rückwärts (nativer Stapel, auch die Wischgeste). Tabs gleiten kurz (`shift`). Mit „Bewegung reduzieren“ blendet
  eine Unterseite kurz über, Tabs wechseln sofort.
- **Keine geteilten Elemente in der App:** Reanimated 4.5 hat sie nur als Versuch hinter einem Schalter beim Bauen
  (`ENABLE_SHARED_ELEMENT_TRANSITIONS`). Im Emulator (Android, Dezember 2026) flog mit Schalter, Grenzen je Screen
  (`SharedTransitionBoundary`) und Vorschau im Profil nichts – nicht einmal ein einfacher Kasten –, und der Schalter tauscht
  für die ganze App die Layout-Animationen aus; es kamen spürbar weniger Bilder durch. Deshalb gleitet die Unterseite als
  Ganzes. Neu versuchen, wenn Reanimated die Funktion ohne Versuchs-Schalter anbietet.

## Profilbild und Platzhalter (#1319)

- Personen und Teams ohne Bild bekommen überall denselben Platzhalter: `components/tls/Avatar.jsx` im Web,
  `mobile/src/components/Avatar.tsx` in der App. Mit Foto zeigt der Baustein das Bild in passender Größe
  (`SizedImage` bzw. `MediaImage`), sonst zwei Buchstaben auf einem dunklen Verlauf.
- Die Rechnung steht in `lib/avatarPlaceholder.js` (Web) und `mobile/src/lib/avatarPlaceholder.ts` (App): Buchstaben aus
  den ersten zwei Wörtern (ein zusammengeschriebener Name zählt an seinen Großbuchstaben), sonst die ersten zwei
  Zeichen; eine von sechs ruhigen Farben aus der Konto-ID, ohne Konto aus dem Namen. Teams bekommen nie die Konto-ID
  dessen, der sie angemeldet hat, sondern ihre Farbe aus dem Namen. Beide Tests lesen dieselben festen Beispiele aus
  `mobile/src/lib/avatarPlaceholder.examples.json` – wer die Rechnung ändert, ändert sie auf beiden Seiten.
- Fotos laden verzögert; oben im Bild (großes Profilbild) `priority`, im Chat-Kopf `loading="eager"`.
- Rund, 24, 32, 40, 48 oder 96 px; im Level-Rahmen `fill`. `member` setzt die kleine goldene Krone – nur, wo die
  Mitgliedschaft schon sichtbar ist (Spielerliste, Profil, eigenes Dashboard).
- Umgestellt: Spielerliste, Profil, Dashboard, Turnierbaum, Freunde und Chat-Kopf im Web, dazu Teilnehmer (Turnier und
  Event), Podium, Gesichter der Teamseite, „Bilanz gegen“ im Profil und das Plattformkonto im Mitgliederprofil (statt des
  grauen Personen-Symbols); Profil, Kopf der Einstellungen, Freunde und Chats in der App. Ein Team ohne Logo steht unter
  den Teilnehmern rund wie im Baum, mit Logo bleibt es eckig. Das Wappen der Teamseite und die großen Porträtkarten des
  Vereinsverzeichnisses bleiben eigene Formen. Es folgen: Spielplan, TV und Benachrichtigungen im Web; in der App Teams,
  Teilnehmer, Profil-Bearbeitung und Benachrichtigungen.
- Prüfung: `e2e/platzhalter.spec.js` (Buchstaben, Farbe, Krone, Team nach Namen) bei jedem Lauf, dazu der
  Bildvergleich `e2e/bildvergleich/platzhalter.spec.js` mit denselben Daten (`platzhalter-daten.js`).

## Formular-Felder (#1326)

- Bausteine: `components/tls/AuthFormFields.jsx` (Gäste und Mitglieder: Text, Passwort, Auswahl, Textfeld, Häkchen),
  `components/tls/FormFields.jsx` (Verwaltung) und `components/tls/GermanDateField.jsx`. Die gemeinsamen Teile
  (Beschriftung, „freiwillig“, Fehler, Häkchen im Feld) stehen in `components/tls/fieldParts.jsx`, das Aussehen in
  `index.css` (`.input`, `.tls-field-…`, `.tls-check`) in der Tailwind-Ebene `components` – Tailwind-Klassen am Feld
  (`pr-12`, `text-sm`) gewinnen also.
- Feld: 44 px hoch, Fläche `surface-2`, 1 px Linie, beim Tippen 1 px Cyan mit leichtem Schein, Platzhalter `quiet`.
  Beschriftung `tls-type-small` (14 px, normal geschrieben, Weiß 85 %).
- Kein „Pflichtfeld“ und kein Stern: Freiwillige Felder tragen `optional` und zeigen klein und grau „freiwillig“ (das
  Wort steht im vorgelesenen Namen). Ist alles nötig, steht oben `AllFieldsNeeded` („Alle Felder sind nötig.“).
  Übergang in der Verwaltung: `FormFields` zeigt an `required`-Feldern noch den leisen Stern (nicht vorgelesen), bis
  jede Verwaltungsseite ihre freiwilligen Felder mit `optional` auszeichnet – sonst sähen dort beide gleich aus.
- Fehler (`error`): Orange (`warn`) mit Symbol und einem Satz unter dem Feld, der sagt, was fehlt („Noch 4 Zeichen -
  mindestens 5.“). Verbunden über `aria-describedby`, vorgelesen als Hinweis (`role="alert"`). Nie Rot.
- Richtig (`valid`, nur Gäste-Bausteine): grünes Häkchen (`ok`) rechts im Feld, erst nachdem man das Feld verlassen hat.
- Häkchen und Auswahlknöpfe: `.tls-check` – 20 px, 2 px Rand, gewählt Cyan mit dunklem Haken; Tastatur-Fokus mit den
  Ecken-Klammern. Die Zeile (`.tls-check-row`) ist mindestens 44 px hoch, Links darin sind unterstrichen.
- Am Handy holt `keepFieldInView` das aktive Feld über die Tastatur. Formulare sind höchstens 560 px breit.
- Prüfung: `e2e/formularfelder.spec.js` (Registrieren und Kontakt bei 390, 768, 1440 und 2560 px, Fehler, axe, 200 %),
  Bildvergleich `e2e/bildvergleich/formularfelder.spec.js`.
- Umgestellt: Registrieren, Anmelden, Passwort vergessen, E-Mail bestätigen und Kontakt. Die Verwaltungs-Formulare mit
  `FormFields` haben das neue Aussehen; „freiwillig“ tragen dort erst die Felder, die vorher „(optional)“ im Text hatten.
  Offen: `optional` an den übrigen freiwilligen Verwaltungs-Feldern (danach fällt der Stern), Seiten mit eigenen Feldern
  (Mitgliedsantrag, Profil bearbeiten, Event-Anmeldung, Setup-Assistent, Verwaltungsseiten mit eigenen `<input>`).

## Laden ohne Springen (#1679)

- Beim Laden steht ein Skelett in der Form des Inhalts, nie ein Kreisel: `components/tls/Skeleton.jsx` (`SkeletonLines`,
  `SkeletonCards`, `SkeletonList`, `SkeletonTable`, `SkeletonImage`, `SkeletonDetailPage`) bzw. `PublicLoadingState` für
  ganze Seiten; in der App `SkeletonList`/`SkeletonCard` aus `components/ListState.tsx`.
- Höhen sind reserviert: Bilder über ihr Seitenverhältnis (`SkeletonImage ratio=…`), ganze Seiten mit mindestens einer
  Bildschirmhöhe.
- Der Schimmer ist ein Band, das nur per `transform` wandert (`.tls-skeleton::after`, App: `translateX` auf dem nativen
  Treiber). Dafür trägt jedes `.tls-skeleton` `position: relative; overflow: hidden` – ein Skelett, das selbst absolut
  sitzen soll, braucht einen Rahmen darum (das Skelett innen, `absolute` außen). Der Inhalt blendet nur über die Deckkraft ein (`SkeletonReveal` bzw. `.tls-content-enter`, App: `FadeIn`).
  Mit „Bewegung reduzieren“ fehlt der Schimmer, der Inhalt steht sofort da.
- Fehler und Leerzustand sind eigene Ansichten (`LoadState`, App: `ErrorState`/`EmptyState`) – das Skelett heißt nur
  „lädt noch“. Wächter: `components/tls/Skeleton.reveal.test.jsx`, `mobile/src/components/ListState.test.tsx`.
- Abnahme: `e2e/skeleton-reveal.spec.js` lädt Startseite, Turnier, Vereinsmitglied und Spielerprofil über eine langsame
  Verbindung (1,5 s) bei 390 und 1440 px und misst den Layout-Sprung (CLS unter 0,05). Mit `SHOT_DIR=…` legt er je
  Seite ein Bild vom Skelett und vom fertigen Inhalt ab.
- Stand: Die Profilseiten nutzen `SkeletonReveal`, auch der Turnierweg und die Ehrungen im Profil laden als Skelett.
  Offen (#1679 bleibt dafür offen): die übrigen Seiten mit „Lade …“ oder Kreisel, `SkeletonImage` auf echten Seiten und
  in der App eigene Platzhalter für Zeile, Bild und Tabelle sowie das App-Profil.

## Wischleisten (`tls-swipe`)

Jede waagrechte Wischfläche trägt `tls-swipe` statt `overflow-x-auto` (Wächter: `styles/swipe.test.js`):

- Dünne Cyan-Leiste auf dunkler Spur, nie versteckt; der Rand läuft weich aus, wo es weitergeht (in Browsern mit
  Scroll-Animationen; sonst bleibt nur die Leiste).
- `position: relative`, damit Screenreader-Text in der Fläche die Seite nicht verbreitert.
- Abstand zur Leiste (8 px), Lage und Scrollen stehen in `:where()` – `pb-0` (Tabellen, Reiter mit Linie) und
  `sm:overflow-visible` (am PC umbrechen) gewinnen immer.
- Eigene Animation am selben Element? Eine Hülle drumherum legen (Beispiel: Sprungmarken in `HonorHeader.jsx`).

Die Seite trägt `color-scheme: dark` und eine dunkle Seiten-Scrollleiste; das Papier der Druckansicht bleibt hell.

## Puls

`.tls-run-pulse` nimmt die Farbe aus `--tls-pulse-rgb` (Vorgabe Cyan, #1305). Varianten: `tls-run-pulse--brand` (Cyan),
`--live` (Rot, „läuft gerade“), `--ok` (Grün).

## Farb-Rollen (#1305)

Jede Farbe hat genau eine Aufgabe. Neue Stellen nehmen die Rolle, nie den Hexwert: als Tailwind-Farbe (`text-warn`,
`bg-ok/10`, `border-live/40`), in CSS als Variable (`var(--tls-honor)`, `rgb(var(--tls-brand-rgb) / 0.3)`), in JS über
`ROLE_COLORS` aus `lib/categoryColors.js`.

| Rolle | Farbe | Wofür | Nicht für |
|---|---|---|---|
| `brand` | Cyan #23AAE1 | Knöpfe, Links, aktiv, „du“, Aufgaben für dich, Hinweise | Zustände |
| `live` | Rot #FF3B30 | nur „läuft gerade“ – und Löschen/Entfernen (`tls-btn--danger`) | Fehler, Abgelehnt, Zähler |
| `warn` | Orange #FF9F43 | Achtung: Problem, Klärung, defekt, Fehler im Formular, fehlt noch, nicht gespeichert, Einspruch, Strafe, Hinweis der Turnierleitung | Wartet |
| `ok` | Grün #1FD08E | offen und frei: Anmeldung/Check-in offen, frei, bereit, erledigt | – |
| `honor` | Gold #FFD700 | Platz 1, Pokal, Preise, Auszeichnung, Mitgliedschaft und Verein | Knöpfe, Warnungen, Turniere |
| `event` | Violett #9F7AEA | die Art „Event“ | – |
| `quiet` | Grau #8E8E99 | vorbei, wartet, Warteliste, abgesagt, abgelehnt, nicht erschienen, Gast, aus | – |

**Vereinsfarbe (#2729):** `brand` ist die Farbe aus dem Logo, `#23AAE1` (RGB 35 170 225). Sie steht an je einer Stelle:
Website `--tls-brand-rgb` in `src/styles/system.css` (Tailwind-Rolle `brand`), Backend `services/brand_colors.py`
(`BRAND_HEX`, `BRAND_RGB`, `BRAND_INT` für Mails, PDFs, Bilder und Discord), App `mobile/src/theme.ts`. Abgeleitete Töne
halten denselben Abstand zur Vereinsfarbe wie vorher zum alten Wert: Hover/gedrückt `#2186B2`, helle Schrift auf
dunklem Grund `#66CDFB` (Fließtext-Link) bzw. `#65D3FB` (hoher Kontrast), dunkle Schrift auf Papier `#125B7B` (PDF)
und `#186F94` (Mail). Bis Dezember 2026 stand überall `#29B6E8`; den Wert kennt nur noch `services/brand_colors.py`,
damit eine so gespeicherte Einstellung (Branding-Akzentfarbe, Discord-Vorlage, Namensfarbe im Shop) beim Lesen als
Vereinsfarbe gilt. Der Wächter `backend/tests/test_brand_color_guard_unit.py` hält ihn aus dem übrigen Repo fern.

Farben je Art (Kalender, Karten, Datums-Kachel) stehen in `KIND_COLORS`: Event Violett, Turnier Cyan, Fast Lap Türkis,
Verein Gold. Die Werte hält `docs/category-colors.json` für Web und App gleich.

Bewusst ausgenommen (Sammel-Optik oder fremde Marken): Level-Rahmen und Erfolgs-Stufen samt Zeremonie, Saison-Deko,
YouTube-Rot, die Ampel im Betrieb (grün/gelb/rot, Fabians Entscheidung 27.11.2026), Medaillen- und Sponsor-Stufe „Gold“. Der Wächter
`styles/colors.test.js` zählt die Rohwerte Gold, Rot und Neon-Grün samt Nebentönen (#FF6B6B, #FF9500, #00D26A, #10B981,
#FFD95A, #FFD21A …), rgba() und Tailwind-Farbstufen (`text-red-300`, `border-amber-400/50` …) **je Datei**; erlaubt ist nur, was in `styles/colors.baseline.json` mit Grund steht (Ratschen-Prinzip).

Weiße Schrift auf vollen Flächen braucht 4,5 : 1 – auf Cyan, Orange, Gold und Grün steht deshalb dunkle Schrift.

**App (#1305):** dieselben Rollen stehen in `mobile/src/theme.ts` (`roles.brand`, `roles.warn`, `roles.ok`, `roles.honor` …).
Das Zustands-Schild (`StatusBadge`) nimmt die zehn Arten aus „Zustands-Schilder“ (#1306); Warnleiste, offener Beitrag,
zurückgewiesene Chat-Nachricht und die Fälle der Turnierleitung stehen in Orange (`roles.warn`). Der Wächter
`mobile/src/lib/colors.test.ts` zählt dieselben Rohwert-Familien wie im Web je Datei, erlaubt ist nur, was in
`mobile/src/lib/colors.baseline.json` mit Grund steht. Einträge mit „Noch nicht nach Rolle geprüft“ sind der offene Rest.

## Deckkraft (#2598)

Tailwind baut nur Deckkraft-Werte aus seiner Skala: 0, 5, 10 … 95, 100. `border-white/8` oder `bg-ok/12` wirken nicht –
die Klasse fehlt im CSS. Gemeinte Zwischenwerte stehen als `/[0.12]` da. Wächter: `styles/opacity.test.js`.

## Farben für Rennserien

Pole (`--tls-pole`, Pink) und schnellste Runde (`--tls-fastest`, Violett) stehen als Rollen in `styles/system.css` –
nur für diese beiden Auszeichnungen.

## Kartenarten (#1310)

Höchstens eine Ebene Rahmen. Innen trennen Linien (`divide-y divide-white/10`, `border-t border-white/10`) oder Abstand –
kein Rahmen im Rahmen, kein umrandetes Schild in einer umrandeten Zeile. Drei Arten, Bausteine in
`components/tls/Karten.jsx`:

| Art | Baustein | Klassen | Wofür |
| --- | --- | --- | --- |
| Fläche | `Surface` | `tls-surface` + `bg-surface-2` (`SURFACE_CLASSES`) | Listen und Inhalte: ohne Rahmen, hebt sich nicht |
| Rahmen | `FrameCard` | `tls-card` + 1 px Rahmen (`FRAME_CLASSES`) | alles zum Anklicken: hebt sich unter der Maus (#1071) |
| Bühne | `stage` an beiden | `tls-surface--stage` bzw. `tls-card--stage` + Verlauf (`STAGE_CLASSES`) | das Wichtigste: Verlauf aus dem Vereinsblau, höchstens eine je Seite |

- Die Fläche trägt nie `tls-card`: Karten-Deko der Saisons hängt nur an Karten, die sich heben
  (`seasons/cardLift.js`, `LIFTING_CLASS`). Der Anker `data-season-anchor="card"` darf an Flächen bleiben.
- Das Aussehen kommt nur aus Tailwind-Klassen, die es im Start-CSS schon gibt – das Start-CSS liegt an seiner Grenze
  (`frontend/PERFORMANCE_BUDGETS.md`). `tls-surface` und die `--stage`-Klassen sind Kennzeichen ohne eigene Regeln.
- Farben nur über die Flächen-Stufen (`--tls-surface-*`, `bg-surface-1`) – so stellt die Markenlinie (#2784) sie an einer
  Stelle um.
- Wächter: `e2e/kasten-im-kasten.spec.js` zählt auf Startseite, Turnier, Dashboard, Mitgliederbereich, Event und Profil
  bei 390 und 1440 px jedes Element mit Rahmen in einem Element mit Rahmen (Formularfelder und `tls-btn` zählen nicht).
  Die Zahl steht in `e2e/kasten-im-kasten.json` und darf nur sinken: Wer eine Stelle umbaut, senkt die Grundlinie im
  selben PR. `KASTEN_ZAEHLEN=1` schreibt die Funde ins Protokoll. Dazu höchstens eine Bühne je Seite.

## Spiel-Plakette (#1317)

Jedes Spiel steht als Kürzel auf seiner Farbe: `components/tls/GamePlaque.jsx` (Größen 20, 24, 34, 44 px, Ecken 6 px,
Verlauf 135° zu einem dunkleren Ton, Outfit 800, feine helle Innenlinie). `GamePlaquePill` setzt den Namen in einer Pille
daneben. Die Logik steht in `lib/gamePlaque.js`.

- Das Kürzel ist der Kurzname des Spiels (am besten bis 4 Zeichen, länger wird kleiner); ohne Kurzname die
  Anfangsbuchstaben des Namens. Für Vorleseprogramme der volle Name. Steht der Name schon daneben: `decorative`.
- Die Farbe legt die Verwaltung fest (Spiel → Allgemein → Plakette, `games.plaque_color`). Leer: eine ruhige Ersatzfarbe
  aus der Spiel-ID (`backend/services/game_plaque.py`), dieselbe Rechnung in Web und Server, `lib/gamePlaque.test.js`
  prüft das. Die Ersatzfarben meiden die Farb-Rollen.
- Der Server liefert `plaque_color` aufgelöst überall mit, wo ein Spiel mitkommt (Turnierliste und -seite, Kalender,
  Profil, Dashboard, News, „Was wir spielen“).
- Erreicht Weiß auf der Farbe keine 4,5 : 1, schreibt die Plakette dunkel – die Verwaltung sagt das beim Wählen.
- App: `mobile/src/components/GamePlaque.tsx` (`GamePlaque`, `GamePlaquePill`) mit derselben Form; die Logik steht in
  `mobile/src/lib/gamePlaque.ts`. Eingesetzt in Turnier- und Eventliste, „Mein Kalender“, Home und Profil (Pille bei „Weitere Teilnahmen“). Dieselben
  festen Werte (Ersatzfarben, Größen, Plaketten) stehen in `mobile/src/lib/gamePlaque.test.ts` und
  `frontend/src/lib/gamePlaque.parity.test.js` – ändert sich die Rechnung auf einer Seite, wird der Test der anderen rot.
- In der App steht das Kürzel in der Systemschrift (fett 800), nicht in Outfit: die App lädt Outfit nicht. Den Namen in
  der Pille bildet `gameLabel` in `mobile/src/lib/gamePlaque.ts` wie `lib/gameLabels.js` im Web (Hauptspiel: Fassung).
  Lädt ein Banner nicht, zeigt die Karte nur die große Plakette als Ersatz, nicht zusätzlich die kleine.
- Bei großer Systemschrift wächst das Kürzel in der App bis 1,5-fach mit (das passt in jede Höhe, die Plakette wird nur
  breiter) und schrumpft bei Platzmangel, statt mit „…“ abzubrechen – so bleibt die Barrierefreiheits-Prüfung der App
  ohne Ausnahme.

## Zustands-Schilder (#1306)

Ein Baustein für jeden Zustand: `components/tls/StatusChip.jsx`. `StatusBadge` (Rohstatus) und `PhaseBadge`
(öffentliche Phase mit Countdown) sind dünne Hüllen darum; neue Stellen nehmen eine der drei, nie ein eigenes Schild.

- **Zehn Arten** (Fabians Variante C – gefüllt fürs Wichtige, „Frei“ seit 27.11.): `soon` Bald, `registration`
  Anmeldung offen, `checkin` Check-in offen, `free` Frei (Station), `live` Läuft, `joined` Du bist dabei, `waiting`
  Wartet, `problem` Problem, `done` Beendet, `cancelled` Abgesagt. Jede hat ein Symbol (Lucide) und ein Wort; die
  Farbe ist nie die einzige Information.
- **Gefüllt** sind nur Anmeldung offen und Check-in offen (Grün `ok`, Schrift `--tls-on-ok`); „Frei“ hat einen grünen
  Rahmen ohne Füllung. **Rot** (`live`) ist nur „Läuft“ – der Punkt (`.tls-live-dot`) pulsiert leise, bei „Bewegung
  reduzieren“ steht er still mit ruhigem Hof. Eine laufende Saison (`active`) steht immer still: `STILL_STATES` in
  `lib/statusKinds.js` („still“ in der JSON-Datei), von Hand `pulse={false}`.
- **Zuordnung** in `lib/statusKinds.js`: jeder bekannte Zustand → `[Art, Wort]` oder `[Art, Wort, Spielart]`, dazu die
  Du-Form der eigenen Anmeldung (`own`: „Du bist dabei“, „Wartet auf Freigabe“). Unbekanntes zeigt das Wort der Stelle
  oder „Unbekannt“, nie den Rohwert. Ein neuer Zustand bekommt hier eine Zeile – und in `docs/status-kinds.json`, die
  die App liest.
- **Cyan heißt „du“** (Fabian Nr. 303): fremde Anmeldungen (`approved`, `registered`, `checked_in` ohne `own`) nehmen
  die ruhige Spielart `quiet` von `joined` – Haken in Grau (`data-variant="quiet"`, `STATUS_VARIANTS`, „variants“ in
  der JSON-Datei). Nur die eigene Anmeldung ist Cyan. Eine Station, an der ein anderes Turnier spielt, ist `waiting`
  („Anderes Turnier“, ohne Puls, Fabian Nr. 304).
- **Eigener Stand** mit Wort vom Server („Mein Kalender“, Eventliste, Event-Programm): `ownBadgeKind(state)` gibt die
  Art (Warteliste wartet, Gefahrenes ist vorbei, sonst „Du bist dabei“), das Team steht als `meta` daneben.
- **Eigene Status-Listen** anderer Bereiche bilden ihre Werte auf die Arten ab, statt eigene Farben zu setzen: Runden
  der Rennserien `ROUND_STATE_KINDS` (lib/referenceCalendar.js), Liga-Anmeldung `APPLICATION_KINDS`
  (LeagueApplicationPanel), Stationen der Hallen-Tafel `STATION_STATES` (lib/tvStationGrid.js). Meldungen der Moderation
  stehen mit Vorsilbe `report_…` in der Zuordnung (#1403): offen ist `problem`, in Prüfung `waiting`, verworfen
  `cancelled`.
- **Liga-Verwaltung** (#2610): Startrechte (`start_right_…`), Spiel-ID im Kader (`id_…`), Plätze über Staffeln hinweg
  (`zone_…`), Vorfälle und der Stand einer Map (`incident_…`, `map_…`), geltende Fassung und Entscheid (`version_…`,
  `decision_void`), Abschluss und Playoffs (`close_…`, `postseason_…`), Strafen (`sanction_…`, auch unter „Meine
  Strafen“) und Verfahren im Reiter „Proteste“ (`procedure_…`) stehen mit Vorsilbe in der Zuordnung – dieselben Rohwerte heißen dort anderes. Verwaltungszeilen sind nie „du“:
  `joined` dort immer ruhig. Was offen oder strittig ist, ist `problem` (orange); eine geltende Strafe auch, nicht rot.
  Wo die Stelle ein eigenes Wort hat („2 offen“), kommt es als `label`. Das leise Atmen genau eines Schilds „In Klärung“
  (#2023) bleibt als Klasse `tls-incident-pulse` am Schild; der Haken einer Einigung setzt sich über `iconClassName`.
- **Finanzen** (#1377): Rechnungsaufträge (`billing_…`) und Zahlungsstand aus Dolibarr (`payment_…`) stehen als Schild
  mit dem Wort vom Server (`labels`, `payment_label`); die Tabelle gibt Art und Rückfall-Wort. Was die
  Finanzverwaltung klären muss (Zuordnung prüfen, gescheitert, überfällig), ist `problem`.
- **Zugangs-Links** (#1377): Der Stand eines Speziallinks oder Zugangslinks (`access_…`) ist eine Eigenschaft – ein
  gültiger Link steht ruhig grau mit Haken (`joined` in der Spielart `quiet`), nie Cyan, denn Cyan heißt „du“.
  Deaktiviert ist `cancelled`, abgelaufen und „Limit erreicht“ sind `done`.
- **Aussehen** in `styles/system.css` (`.tls-status-chip[data-kind]`): Outfit 600, 12,5 px (`--tls-chip-size`),
  groß 14 px (`size="lg"`), Symbol 13 px, normal geschrieben, bricht nie um. Auf Bildern `onMedia`: Unterlage
  `--tls-chip-underlay` (94 % des Grunds, „media“ in der JSON-Datei) unter Schild und Countdown – auch auf einem weißen
  Bild über 4,5 : 1.
- **Countdown** nie im Schild: `meta` setzt ihn als `tls-type-small` daneben (`.tls-status`, bricht am Handy darunter
  um). `PhaseBadge` macht das selbst, mit `lib/countdownRule.js` (#1264) und der Tagesangabe mehrtägiger Events;
  `phaseDayInfo(phase)` gibt „Tag 2/3“ auch Stellen ohne Countdown (Kalender).
- **App** (#1306): `mobile/src/components/StatusBadge.tsx` zeigt dieselben zehn Arten mit Symbol (Ionicons, „Frei“
  als Blitz, weil Ionicons keinen Stecker hat), Wort in 12 pt und Strichstärke 600, normal geschrieben. Art und Wort
  kommen aus `mobile/src/lib/statusKinds.ts`, einer Kopie von `docs/status-kinds.json` – `statusKinds.test.ts` hält
  beide gleich. Ein neuer Zustand kommt deshalb auch dort dazu. Die Regeln sind dieselben wie bei `StatusChip`: `kind`
  von Hand geht vor, sonst bestimmt die Phase und dann der Status, `own` nimmt die Du-Form, `variant="quiet"` die ruhige
  Spielart. Wie bei `PhaseBadge` zeigt ein bekannter Zustand das Wort der Tabelle, das Wort der Phase vom Server nur
  bei Unbekanntem; „Tag 2/3“ mehrtägiger Events steht daneben. Der Countdown steht als kleiner Text daneben (`meta`)
  und rutscht darunter, wenn kein Platz ist.
- **Keine zweite Zustandszeile:** Was das Schild sagt, steht nicht noch einmal darunter. Die Turnierkarte zeigt zur
  Anmeldung nur ruhigen Text mit Zusatz (Frist, „öffnet am …“), siehe `registrationLine` in TournamentCard.jsx.
- **Teilnehmerliste der Turnierseite** (#1330, `tournament/ParticipantGrid.jsx`): Der Normalfall trägt kein Schild –
  im Check-in ein kleines grünes Häkchen am Bild, davor und nach dem Start nichts. Ein Schild bekommt nur, wer abweicht:
  „Fehlt noch“ (`problem`, nur im Check-in), Ausstehend, Warteliste, Abgelehnt, Nicht erschienen. Die Zählung steht als
  Kopfzeile mit grünem Balken darüber („12 eingecheckt · 1 fehlt noch“, vorher „13 angemeldet · 3 Plätze frei“,
  `lib/participantGrid.js`). Die **Event-Seite** nimmt dasselbe Raster (#2676, `scope="event"`): Die Kopfzeile
  (`ParticipantSummary` mit `parts`) ist dort die einzige Stelle für Anmeldungen, Plätze und Warteliste („6 Anmeldungen ·
  8 Plätze belegt · 22 frei“, beim Einlass „6 von 8 Personen da · 2 fehlen noch“; Einlass sagt der Server mit
  `admission_active`). Umgebrochen wird nur zwischen den Teilen. Unter dem Namen steht „+2 Begleitung“, und ein Schild
  trägt nur „Fehlt noch“. Die Warteliste steht als eigenes Raster ohne Kopfzeile und ohne Schild. Kacheln hinter
  „+N weitere“ heben sich gestaffelt ins Bild (höchstens acht Stufen, bei „Bewegung reduzieren“ sofort) - gemerkt nach
  Kennung, damit Live-Nachladen nichts erneut bewegt; die erste neu sichtbare Kachel bekommt den Fokus.
- **Andere Modi** (TV-Station „Aufgerufen“, Tage eines Events) nehmen eine Art direkt: `<StatusChip kind="soon"
  label="Aufgerufen" />`.
- **Crossplay** (#2679): Turnier und Fast Lap mit mehr als einer Plattform tragen `<StatusChip status="crossplay" />`
  (`CrossplayChip` in `components/tls/Crossplay.jsx`) – eine Eigenschaft, kein Ablauf: ruhiges Grau mit Haken wie eine
  fremde Anmeldung, nie Cyan. Die Plattformen stehen kurz daneben („PC · PS5 · Xbox Series“, `platformLine`).
- **TV:** `TvPill kind=…` bzw. `TvStatusPill status=…` (components/tv/TvParts.jsx) – dieselben Arten in Beamer-Größe
  (`tv.css`, `.tv-pill--status`), mit Kontrast-Modus.

Wächter: `lib/statusKinds.test.js` hält JS, JSON und CSS gleich und prüft, dass jeder Zustand aus StatusBadge,
PhaseBadge, Server (`models.py`, `public_phase.py`) und Aufrufern eine Art und ein Wort hat. `scripts/check-contrast.js`
rechnet jede Art und Spielart auf Grund und Fläche 1 bis 3 und auf einem weißen Bild nach (mindestens 4,5 : 1).
Playwright: `e2e/zustands-schilder.spec.js` (alle zehn Arten auf Startseite, Dashboard, den Stationen der Turnierleitung
und der öffentlichen Turnierseite).

## Seitenrahmen und Abstände (#1309)

Alle Seiten beginnen an derselben linken Kante wie das Logo. Kopfzeile, Fußzeile und Inhalt nehmen `tls-container`
(`frontend/src/styles/system.css`): bis 1792 px breit (#426), mittig, Rand `--tls-edge` – 16 px am Handy, 24 px ab
640 px, 20 px in der kompakten Kopfzeile (1024–1439 px) und 32 px ab 1440 px.

- **Textseiten** werden schmaler, aber nicht eingerückt: im `tls-container` ein Kasten `tls-read` (720 px, links).
  Kein `max-w-3xl … max-w-6xl` mit `mx-auto` mehr auf öffentlichen Seiten und im Mitgliederbereich – ein schmaler
  Kasten ohne `mx-auto` (links an der Kante) ist erlaubt.
- **Abstände** nur aus der Reihe 8 · 16 · 24 · 32 · 48 · 72 px (Tailwind `2 · 4 · 6 · 8 · 12 · 18`). Zwischen
  Abschnitten `tls-section`: 48 px am Handy, 72 px ab 1024 px. Innen: Symbol zu Text 8, in der Karte 16, Karte zu
  Karte 24, Titel zu Inhalt 32.
- **Kein Springen** beim Seitenwechsel: alle Seiten teilen Kante und Rand. `scrollbar-gutter: stable` ist bewusst
  nicht gesetzt – mit offenem Dialog bliebe rechts ein 15 px breiter Streifen ohne Abdunkelung.
- Die Verwaltung hat ihr eigenes Gerüst (`AdminLayout.jsx`) und bleibt.
- **Breitbild (#1247):** nur Turnierbaum und Galerie werden ab 1920 px breiter, bis 2400 px (`min-[1920px]:max-w-[2400px]`);
  Lesetexte, Listen und Tabellen bleiben im `tls-container`. Im Baum wachsen die Spalten mit der Leinwand
  (`--tls-bracket-col`, 232 bis 420 px, `tls-bracket-wide` in `index.css`), Schrift und Bilder der Karten eine Stufe
  größer; auf Liga-Seiten und im TV bleibt es bei 232 px. Galerie: Album 5 Spalten ab 1536 px, 6 ab 1920 px; Übersicht 6
  ab 1920 px (`lib/gallerySizes.js` rechnet `sizes` mit). Darunter (1440 px) ändert sich nichts. Playwright:
  `e2e/wide-screens.spec.js` (1440, 1920, 2560 px, Bildschirmfotos als Anhang).

Wächter: `styles/layout.test.js` (mittige Schmal-Kästen gegen `styles/layout.baseline.json`; umgebaute Stellen müssen
aus der Grundlinie raus). Playwright: `e2e/linke-kante.spec.js` (Kante von Inhalt und Logo bei 768, 1440 und 2560 px,
höchstens 1 px daneben; erstes Vorstands-Porträt an der Kante; Abschnittsabstand bei 390 und 1440 px; mit `SHOT_DIR=…`
Bilder je Seite). Bildvergleich: `e2e/bildvergleich/vereinsseiten.spec.js` („Über uns“ und Vorstand bei 390, 768, 1440
und 2560 px, [Bildvergleich](bildvergleich.md)).
Umgebaut sind Kopf, Fuß, Startseite, Über uns (mit Werten), Vorstand und „Mitglied werden“ (Teil 1) sowie die
Textseiten (Teil 2): Datenschutz, Impressum, Nutzungsbedingungen und „Neu“ in `tls-read`; FAQ, Hilfe-Thema und Kontakt
behalten ihre Breite (`max-w-4xl`, Raster, Bilder, Formular), stehen aber links an der Kante. Teil 3: Partner, Saison,
aktuelle Saison im vollen Container; Antrag, Liga-Übersicht, Rangliste und Serien links mit eigener Breite; leere
Zustände von Teams und Turnier in `tls-read`. Teil 4: Dashboard, Erfolge, Liga-Regeln, Event-Leitung und Shop im vollen
Container; Dienst-Seiten, Teilen-Seiten, Ostersuche, Benachrichtigungen und Produktseite links mit eigener Breite.
Mittige Hinweis- und Fehlerzustände (`text-center`, „nicht gefunden“, „kein Zugriff“) bleiben mittig wie die Fehlerseite
und zählen im Wächter nicht. Teil 5: Kasse und Bestellung links mit eigener Breite (`max-w-3xl`) – die Grundlinie
ist damit leer, jeder neue mittige Schmal-Kasten schlägt an. Ihre Kante misst `e2e/shop-checkout.spec.js` (768, 1440
und 2560 px, mit nachgestellter Anmeldung).

## Lesetext (#1308)

Alles, was man liest, steht im selben Stil: `.prose-cms` in `frontend/src/index.css`. Im Einsatz in News-Artikeln
(`RichContent`), Event-Beschreibung und -Programm, Turnier- und Fast-Lap-Beschreibungen, Profil-Texten, Datenschutz,
Impressum und Nutzungsbedingungen (`LegalPages.jsx`). „Über uns“ setzt seine Absätze in `tls-type-body`, den Kopftext
als Vorspann (`tls-lead`).

- **Text** in der Stufe „Text“ (17 / 16 px), Zeilenabstand 1,65, Farbe Weiß 80 %. Links bündig.
- **Lesebreite:** Zeilen mit im Mittel höchstens 70 Zeichen. Absätze, Listen und Zitate sind höchstens **46ch** breit,
  nicht 70ch – `ch` ist die Breite der Null, und die ist in Outfit 0,66 em; 70ch ergäben gut 95 Zeichen je Zeile.
  Zwischentitel und Vorspann haben dieselbe Breite in ihrer Größe (h2 33ch, h3 und Vorspann 41ch). Begriff/Wert-Zeilen
  (`dl`, Impressum und Datenschutz) dürfen 64ch breit sein, damit Adresse und Mail Platz haben. Bilder (allein im
  Absatz), Tabellen und Code nehmen die ganze Spalte. Editor (`.tiptap-editor`) und Regelwerk (`.tls-rules-doc`, eigene
  Breite) nehmen keine Lesebreite.
- **Vorspann:** `tls-lead` für einen Auszug über dem Text (News-Auszug, Einleitung der Rechtstexte), sonst der erste
  Absatz mit `prose-cms--lead` (Event-Beschreibung) bzw. `tls-lesetext--lead` um `RichContent` (News ohne Auszug).
  Größe der Stufe „Kartentitel“ (19 / 17 px) ohne Fett, Weiß 90 %.
- **Zwischentitel:** h1/h2 als „Abschnitt“, h3–h6 als „Kartentitel“, Outfit, normal geschrieben. Ein Emoji am Anfang
  fällt beim Anzeigen weg (`lib/headingEmoji.js`: `stripHeadingEmoji`, in `RichContent`, Event-, Turnier- und
  Fast-Lap-Seite, Saison-Regeln, Anmelde-Blatt und der Editor-Vorschau; nicht im Editor selbst, dort bearbeitet man den
  Inhalt). ©, ® und ™ bleiben stehen, außer mit Emoji-Darstellung (U+FE0F); Tag-Flaggen (England, Schottland, Wales)
  fallen samt ihren unsichtbaren Tag-Zeichen weg. Gespeichert bleibt der Text, wie er geschrieben ist; der Editor zeigt einen
  Hinweis (`hasHeadingEmoji`). Ein Titel nur aus Emojis bleibt stehen. Das Regelwerk (Server-HTML) schaltet Vorschau und
  Hinweis ab (`stripsHeadingEmoji={false}`).
- **Listen** mit kurzem cyanem Strich (`list-style-type`, damit Vorlesehilfen die Liste weiter ansagen), Nummern in Cyan
  mit gleich breiten Ziffern.
- **Zitate** mit goldenem Strich links (`--tls-honor`), kursiv; aufeinanderfolgende `>`-Zeilen rücken zu einem Zitat
  zusammen.
- **Links** im Fließtext Cyan mit leisem Unterstrich (Cyan 40 %, beim Zeigen voll) – nach WCAG 1.4.1 nicht nur an der
  Farbe erkennbar (axe `link-in-text-block`). Ein Link allein im Absatz wird „Zur Turnierseite →“: `markdownLite`
  setzt `p.prose-cms-more`, der Pfeil fährt 3 px wie bei `tls-card__arrow` und wird nicht vorgelesen. Auf eine fremde
  Seite (`http…`) steht „↗“ statt „→“. Erwähnungen
  (`/u/…`) bleiben Erwähnungen (#1149).
- **Bilder** nie breiter als die Spalte und nie größer als im Original – ein Foto reicht am Handy über die ganze
  Spalte, ein kleines Symbol bleibt klein. Im Satz bleibt ein Bild in der Zeile, allein im Absatz steht es als Block
  (`markdownLite`: `p.prose-cms-image`, weil CSS Text neben einem Bild nicht sieht); **Tabellen** wischen in ihrem Rahmen (`tls-swipe`-Leiste),
  die Seite scrollt nie seitlich; lange Wörter und Adressen brechen um.

Playwright: `e2e/lesetext.spec.js` (News-Artikel, Event-Beschreibung, Datenschutz und Impressum bei 390, 768, 1440 und
2560 px: Zeichen je Zeile gezählt, Schriftgröße, Vorspann, Zwischentitel ohne Emoji, Listen, Zitate, Links, kein
seitliches Scrollen, axe Kontrast und Links im Text). Vitest: `lib/headingEmoji.test.js`, `RichContent.test.jsx`,
`markdownLite.test.js`. Die App (`RichText.tsx`) folgt in einem eigenen Paket.

## Nichts Wichtiges mit „…“ (#1314)

Titel, Namen, Daten, Orte, Rollen und Zustände werden nie mit „…“ gekürzt. Sie brechen um; ein Titel darf zwei Zeilen
haben, danach kommt er eine Stufe kleiner und steht trotzdem ganz da. „…“ bleibt nur Vorschau-Texten (Anrisse,
Beschreibungen, fremde Stream-Titel) und technischen Werten (Hash, Token, Pfad, Link) – beide mit vollem Text im `title`.

- **Umbrechen:** `tls-wrap` (index.css) – Umbruch an Leerzeichen und Bindestrich, deutsche Silbentrennung ab zehn
  Buchstaben, `min-width: 0` für Flex- und Grid-Zeilen. Dazu `tls-wrap--name` für Personen-, Team- und Servernamen
  (keine Silbentrennung) und `tls-wrap--title` für Seiten- und Kartentitel (keine Silbentrennung, gleich lange Zeilen).
  Mitten im Wort bricht nur ein Wort, das allein breiter ist als seine Zeile.
- **Eine Stufe kleiner:** `isLongTitle` (Karten, ab 70 Zeichen) und `pageTitleClass` (Seitentitel neben dem
  Teilen-Knopf, ab 30 Zeichen `tls-title--long`) in `lib/longTitle.js`; Namen im Kopf `headNameClass` (`lib/headName.js`).
  `tls-title--long` ist auf jeder Breite 0,82 des normalen Seitentitels (PC 36 statt 44 px, Handy 23 statt 28 px).
- **Zusammengesetzte Turniertitel:** `splitTournamentTitle` bzw. `titleParts` (`lib/tournamentTitle.js`) – Event und Tag
  klein als Etikett über dem Namen, das Spiel fällt weg, wo es schon steht. Turnierkarte und Turnierkopf nutzen sie.
- **Teilen neben dem Titel:** `ShareButton compact` – an Handy und Tablet (bis 1023 px) nur das Symbol (44 px, Wort im
  `aria-label` und als Tooltip), damit der Titel die Zeile hat.
- **Daten** kürzer statt abgeschnitten: die Form aus #1307 (siehe unten).
- **Namen in Karten und Zeilen:** `nameWrapClass` (`lib/headName.js`) – `tls-wrap tls-wrap--name`, solange kein Wort
  13 Zeichen erreicht; mit so einem Wort („Weltmeisterschaftsqualifikant“) `tls-wrap`, damit es in einer schmalen Spalte
  mit Trennstrich bricht statt mitten im Wort. In sehr schmalen Spalten (Turnierbaum, Gesichter der Teamseite) gleich
  `tls-wrap`. Dazu `<BreakableName>` (`lib/breakableName.js`): Umbruchstellen nach `_`, `.`, `-` und `@` als `<wbr>`
  (kein unsichtbares Zeichen im Text) – „xX_Nebelwolf_Xx.“ / „Rudel“ statt „…Xx.Rud“ / „el“; die Teile zählen für
  `nameWrapClass` als Wörter.
- **Gleiche Höhen:** Karten in einer Reihe (Raster) bleiben gleich hoch; was unten steht (Termin und Station im
  Spielplan, Stand auf der Spielseite, Punkte im Podest der Erfolge), sitzt mit `mt-auto` unten, auch wenn ein Name
  umbricht. Zwei Eingabefelder nebeneinander stehen auf gleicher Höhe (Beschriftung `flex flex-col`, Feld `mt-auto`).
- **TV:** feste Flächen – ein langer Name kommt eine Stufe kleiner (`data-fit`, `.tv-t-name[data-fit="small"]`; der
  Meister am Podest bis „micro“), statt mit „…“ zu enden. Die Folie „Tabelle“ rechnet je Name, ob er in eine Zeile
  passt (`lib/tvTable` `tvNameRows`, mit einer Einheit Luft): sonst eine Stufe kleiner, dann umbrochen; die Zeilen
  werden so hoch wie der längste Name, und passt es dann nicht mehr auf ein Bild, blättert die Folie. Die Aufruf-Tafel
  verkleinert ein Stationswort über 12 Zeichen weiter (`data-fit="long"`) und bricht es erst ganz zuletzt um (#2719).
- **Druck:** In den Listen (Tabelle, Spielplan, Check-in-Liste, Tagesplan) brechen Namen und Texte um (`tls-print-wrap`);
  `lib/printView` rechnet jede Zeile so hoch wie gewohnt plus eine Textzeile je Umbruch in ihrer längsten Zelle (wie beim
  Dienstplan), ein Lauf teilt sich nach Höhe statt nach Zahl (#2719). Im Turnierbaum steht ein langer Name eine Stufe
  kleiner (`data-fit="small"`) und bricht notfalls um; sein Platz wird höher (`treeSlotFit`), Karten, Spalten und große
  Läufe rechnen mit diesen Höhen. Ein langer Rundenname steht kleiner in zwei Zeilen (`treeTitleFit`). Ob ein Name passt,
  wird im Browser gemessen (Canvas in der Druckschrift, fett für den Sieger) – Großbuchstaben sind breiter, als eine
  Zählung annimmt; ohne Canvas schätzt `estimateTextWidth` vorsichtig.

Wächter: `styles/truncate.test.js`. Gezählt wird im Code `truncate`, `text-ellipsis`, `line-clamp-N`,
`line-clamp-[n]`, `[-webkit-line-clamp:n]`, `textOverflow`/`WebkitLineClamp` im `style` und die Verwendung jeder
Klasse, deren CSS-Regel kürzt (`.tv-standings__name`, `.tls-print-ellipsis` …, aus den CSS-Dateien ermittelt), im CSS
`text-overflow: ellipsis` und `-webkit-line-clamp`. Teil 1 (öffentliche Seiten außerhalb von Profil, Team, Liga und
Turnier, dazu die Verwaltung) erlaubt nur die Kürzungen in `ALLOWED`, jede mit Grund. Alle übrigen Dateien zählen nach
dem Ratschen-Prinzip gegen `styles/truncate.baseline.json`: mehr ist rot, wer Stellen umstellt, senkt die Zahl mit.
Playwright: `e2e/no-ellipsis.spec.js` (kein Element mit abgeschnittenem Text, kein Wort, das mitten im Wort umbricht –
in keinem sichtbaren Text, bei 360, 390, 768 und 1440 px –, keine halbe Kachel allein, kein seitliches Scrollen). Stufe 2
(`e2e/fixtures/longTextMocksStage2.js`): Turnierbaum, Spielplan, Spielseite, Teams, Erfolge, Mitglieder, Spieler,
Partner, Server und Nachrichten, dazu gleich hohe Karten im Spielplan. Vorschau-Texte außerhalb eines `p` tragen
`data-preview`.
Stufe 3 (#2719), erster Teil: die Ergebnis-Eingabe (`components/tls/results/`) zeigt Namen, Runde und Satz ganz –
Namen über `nameWrapClass` und `<BreakableName>`; gekürzt bleiben nur Link und Prüfsumme eines Nachweises (im `title`).
Zweiter Teil: TV-Tabelle und Aufruf-Tafel (oben unter **TV**), geprüft in `e2e/tv-standings.spec.js` und
`e2e/tv-hall.spec.js` bei 1280 und 1920. Dritter Teil: die Listen der Druckansicht (oben unter **Druck**), geprüft in
`e2e/druck-lange-namen.spec.js` hoch und quer. Vierter Teil: der Turnierbaum im Druck (ebenda). Fünfter Teil: die
Fast-Lap-Verwaltung (`components/tls/fastlap/`) – Fahrer, Gäste, Station, Versuch und Strecke stehen ganz (`nameWrapClass`,
`<BreakableName>`, sonst `tls-wrap`), auch in den Knöpfen „Am Start“ und der Gästewahl; geprüft im schlimmsten Fall von
`e2e/fastlap-event.spec.js` bei 375 und 1366 px. Sechster Teil: Serien und `AccountBox` – auf der Serienseite die
Rangliste je Kennzahl der Statistik, die Lobby-Ansicht der Turniertage und der Kopf des Original-Vollbilds, in der
Verwaltung der Kasten „Konto“ des Vereinsprofils (Name, @Benutzername, E-Mail, auch in den Suchtreffern); geprüft in
`Series.longNames.test.jsx` und `AccountBox.longNames.test.jsx`. Die Map-Zeile der Team-Liga bricht seit
dem Umbau der Team-Liga (#2025) um. In `SeoPreviewPanel` kürzen nur noch die Nachbildungen der Google- und
Teilen-Vorschau (in `ALLOWED`, weil Google selbst so kürzt); der Link darunter bricht um. Damit ist Stufe 3 abgeschlossen.

## Datum (#1307)

Ein Datum steht überall in einer Form: **„Sa 23. Mai · 18:00“** – Wochentag kurz, Monat ausgeschrieben („Jänner“), das
Jahr nur bei einem anderen Jahr, Nahes als „heute 18:00“ / „morgen 18:00“. Gerechnet wird in Wiener Zeit.

- **Website** (`frontend/src/lib/datetime.js`): `formatWhen` (mit `time: false` nur der Tag, mit `relative: false` ohne
  heute/morgen), `formatRange` für Zeiträume („Fr 19. – Sa 20. Juni“, „Mo 30. November – Mi 2. Dezember“), `formatAgo`
  für Vergangenes in Listen („vor 12 Min.“), `formatClock` („18:00“), `formatMonth` („Februar 2026“), `formatWeekday`
  („Sa“), `formatOfficialDate` („23.05.2026“). `formatDateTime`/`formatDate` rufen `formatWhen`.
- **Server** (`backend/services/date_text.py`): dieselben Hilfen; Mails, Discord, Teilen-Bilder, Kalender-Abo und
  gespeicherte Meldungen nehmen `format_moment` – die feste Form ohne heute/morgen, weil man sie später liest.
- **App** (`mobile/src/lib/format.ts`): dieselben Hilfen wie die Website – `formatWhen`, `formatRange`, `formatAgo`,
  `formatClock`, `formatOfficialDate`; `formatDateTime`/`formatDate` rufen `formatWhen` (Platzhalter „Noch offen“).
  Benachrichtigungen, Helferruf und Feedback nehmen `formatAgo`, Rechnungen `formatOfficialDate`, „Mitglied seit“
  `formatMemberSince` (nur Jahr bzw. Monat, wenn mehr nicht bekannt ist). Umgestellt sind auch Kalender, Chatliste,
  Turnier-Hub, Teamseite, nächstes Ligaspiel, Spieltag und Prestige. **Noch mit eigener Form:** Liga (Team, Staffel,
  Gesamtwertung, Startrechte, Check-in, Anmeldung, Strafen, Slots), Referenzen, Mitgliederbereich, Ehrungen, Serien,
  Galerie, Tageswahl, Beiträge, Saisonpass, Osterjagd und das Kalender-Abo.
- **Ohne heute/morgen** (`relative: false`): Sätze mit „am“/„vom“, Gedrucktes, Geteiltes. „· 18:00 Uhr“ gibt es nicht;
  nach der Uhrzeit allein bleibt „Uhr“ („Antreten bis 18:00 Uhr“).
- **Amtlich „23.05.2026“** bleibt für Rechnungen, Urkunden, PDF-Listen, Mitgliedsausweis, Rechtstexte, Statuten und das
  Regelwerk. CSV-Ausfuhren schreiben „14.03.2026“ bzw. „14.03.2026 18:05“ (`formatAdminDate`/`formatOfficialDate`, Server
  `format_official_moment`) – sortierbar, mit Jahr, nie „morgen“. Eine neue Server-Ausfuhr kommt mit ihrer Funktion in
  `CSV_OFFICIAL` (Wächter: ruft nie die Anzeigeform) und bekommt einen Verhaltenstest in `test_csv_dates_unit.py`.
- **Countdown** (`lib/countdownRule.js`, #1264): eigene Sätze („in 3 Tagen“, „im März“), das Datum dazwischen aus
  `formatWhen`/`formatRange` – im Dezember also „Sa 9. Jänner 2027“.
- **Barrierefreiheit:** `components/tls/When.jsx` schreibt einen Termin als `<time dateTime>`; der Mittelpunkt steht
  `aria-hidden` da und wird nicht vorgelesen. Im Einsatz auf Turnierkarten, Startseite (News), News-Liste, Glocke und
  Benachrichtigungen, Match-, Event-, Turnier- und Live-Seite, Spielplan, Event-Leitung, Team-Chat und Dashboard.
  Übrige Texte aus `formatWhen` (Sätze, Tabellen in der Verwaltung, Attribute) sind reiner Text; dort liest eine
  Vorlesehilfe mit hoher Satzzeichen-Stufe den Mittelpunkt mit. Neue sichtbare Termine nehmen `<When>`.
- **Eingabefelder** (`GermanDateField`, `datetime-local`) bleiben, wie sie sind.

Dieselben Fälle für Web, Server und App: `docs/date-cases.json` (Sommerzeit, Mitternacht in Wien, Jahreswechsel,
Zeiträume über Monats- und Jahresgrenzen). Wächter: `lib/dateForms.test.js` (keine eigenen Datumsformen in `src/`,
Ausnahmen mit Grund, die noch abweichen müssen; `Intl.DateTimeFormat` mit Tag oder Monat in jedem Gebietsschema außer
den ISO-Schlüsseln `en-CA`/`sv-SE`) und `backend/tests/test_date_text_inventory_unit.py` (kein `%d.%m`, `%-d.%-m`,
`%d. %B`, `{tag}.{monat}`, `"{}.{}.".format(...)` außerhalb der amtlichen Stellen). Der Adventkalender nutzt die Form seit #2619 auch („öffnet sich am Sa 5. Dezember · 06:00“). Tests mit Datums-Texten laufen mit fester Uhr: `runAtTestClock()` aus `src/testClock.js`, in Playwright
`page.clock.install`.

### Gespeicherte Zeitpunkte (#1568)

Geschrieben wird jeder Zeitpunkt mit Zone (`models.ClubDateTime`, `date_text.to_utc_iso`). Gelesen wird über
`date_text.as_utc`: Text ohne Zone ist Wiener Uhr, ein BSON-Datum ohne Zone UTC, ein reiner Tag („2026-05-23“)
Mitternacht UTC. Wie viele Altwerte ohne Zone noch in der Datenbank liegen, zählt
`backend/scripts/zeitwerte_zaehlen.py` (Feldliste `TIME_FIELDS` in `backend/services/zeitwerte_zaehlen.py`). Das
Skript **liest nur** – kein Schreibzugriff, keine Migration, kein Index. Beispiele nennen nur Dokument-IDs.

```bash
docker compose exec backend python scripts/zeitwerte_zaehlen.py
docker compose exec -T backend python scripts/zeitwerte_zaehlen.py > /tmp/zeitwerte-bericht.json
```

Die Tabelle je Sammlung.Feld (mit Zone, ohne Zone, reiner Tag, BSON-Datum, leer, unlesbar) steht auf stderr, der
JSON-Bericht auf stdout; die letzte Zeile lautet „Betroffen: N Werte ohne Zone in M Feldern“.

### Datums-Kachel (#1318)

Fabians Variante A: links in jeder Termin-Zeile `components/tls/DateTile.jsx` – oben der Wochentag („heute“, wenn der
Termin heute ist oder gerade läuft) weiß auf der dunklen Farbe der Art (`KIND_COLORS_DARK`: Event Violett, Turnier
Cyan, Fast Lap Türkis, Verein Gold, jede mit mindestens 4,5 : 1), groß der Tag, darunter der Monat kurz („Jän“).
Mehrtägiges (ab 24 Stunden) zeigt „30.–2.“ und beide Monate („Nov–Dez“). Vorlesehilfen hören „Freitag, 30. November“
bzw. „… bis Mittwoch, 2. Dezember“; die Kachel ist ein `<time dateTime>`. Größen `sm` 44, `md` 52 (Vorgabe), `lg` 64 px;
`grow` wächst ab 1024 px auf 64 px (Kalender „Als Nächstes“). Die Teile rechnet `dateTileParts` in `lib/datetime.js`
(Wiener Tage), Maße und Fälle stehen in `frontend/src/lib/dateTile.cases.json` – die App nimmt dieselbe Datei.
Neben der Kachel steht nur noch die Uhrzeit, nicht noch einmal das Datum; mehrtägige Events auf der Startseite sagen
„3 Tage“ und, wenn sie laufen, den Stand. Ausnahme: Ligen behalten den Zeitraum der Season (`periodLine`), weil die
Kachel das Jahr nicht zeigt. Zusammengefasste Event-Tage im Kalender sind ein
Zeitraum, auch unter 24 Stunden (`tileSpan` gibt `multi` an die Kachel).

Im Einsatz: Startseite („Nächste Termine“), Kalender (Liste, „Mein Kalender“, „Als Nächstes“), Dashboard („Nächste
Termine“), Mitgliederbereich (nächste Versammlung, Helferdienste). Noch offen: Event-Liste und Turnierliste (dort heute
Karten mit Bild, die Kachel kommt mit dem Karten-Umbau). Tests: `lib/dateTile.test.js`,
`components/tls/DateTile.test.jsx`, `e2e/datums-kachel.spec.js` (390/768/1440/2560 px, axe-Kontrast des Kopfs).

In der App: `mobile/src/components/DateTile.tsx`, die Teile rechnet `dateTileParts` in `mobile/src/lib/format.ts`.
`mobile/src/lib/dateTile.test.ts` liest dieselben Fälle, Breiten und Farben (`dateTile.cases.json`,
`docs/category-colors.json`). Breiten und Tag wie im Web; Kopf, Monat und kleine Zeiträume stehen auf 12 Punkten statt
10/11 px, weil die App nichts unter 12 Punkten schreibt. Im Einsatz: Events-Tab (Karten über `ContentCard` mit `tile`,
das Bild rückt daneben und wird kleiner), Home („Heute und Live“, „Meine nächsten Termine“), Versammlungen und
Helferdienste (je Veranstaltung; die einzelnen Dienste nennen ihren Tag weiter selbst).

## Ein Wort je Sache (#1238, #2477)

Website, Server (Meldungen, Mails) und App nehmen dieselben Wörter: „Anmelden“ statt „Login“ oder „einloggen“, „Konto“
statt „Account“, „Captain“ nur in der Liga, sonst „Teamleitung“. Die Liste steht in `docs/words.json` (`words` und die
Ausweichformen in `avoid`); `frontend/src/lib/words.js` hält dieselben Werte. Die Verwaltung hat ihre eigene Liste
(`adminWords.js`).

- Fehler wertet die App am Kennzeichen `X-Auth-Error` aus, nicht am Text: `email_verification_required`,
  `mfa_challenge_invalid`, `account_banned` (Konto gesperrt), `account_inactive` (Konto deaktiviert). So darf sich der
  Satz des Servers ändern.
- Bewusst ausgenommen: Rechtstexte (`services/site_texts.py`, versioniert, eine neue Fassung braucht eine eigene
  Entscheidung), der Ausgangsstand der Erfolge (`achievement_catalog/legacy.py`, in der Verwaltung pflegbar), Suchwörter
  und fremde Produktnamen („Facebook Login“). Die Gründe stehen je Datei im Wächter.

Wächter: `frontend/src/lib/words.test.js` (Website und Hilfe, Liste gleich mit `docs/words.json`),
`backend/tests/test_words_unit.py` (alle Texte im Code, ohne Kommentare und Docstrings), `mobile/src/lib/words.test.ts`
(sichtbare Texte der App; der Bildschirm-Name „Login“ zählt nicht).
