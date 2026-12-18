# Frontend Performance Budgets

Stand: 2026-12-17 (Bundle-Abschnitt, #2417); übrige Abschnitte 2026-06-01

Diese Budgets gelten fuer die oeffentliche Website und sollen bei groesseren UI-, SEO- oder Medien-Aenderungen geprueft werden.

## Core Web Vitals

- LCP: unter 2.5 s auf mobilen 4G-Verbindungen fuer Startseite, Turnierdetail, Newsdetail und Eventdetail.
- CLS: unter 0.10 auf allen Public-Seiten; Karten, Hero-Bilder, Tabellen und Banner brauchen feste Aspect-Ratios oder stabile Hoehen.
- INP: unter 200 ms fuer Navigation, Filter, Suche, Galerie-Lightbox und Formularaktionen.
- TTFB: unter 800 ms fuer gecachte Public-Routen; unter 1.2 s fuer dynamische Detailseiten.

### Ladezeit-Budget der Startseite am Handy (Prüftor, #1660)

Das [Prüftor](../docs/entwicklung/prueftor.md) misst bei jedem PR mit sichtbaren Änderungen die Startseite am Handy
(`e2e/prueftor-ladezeit.spec.js`): gebautes `dist` hinter einem gzip-Server wie nginx, Chromium headless, Pixel 5,
„Handy 4G“ (9 Mbit/s herunter, 1,5 Mbit/s hinauf, 100 ms Umlaufzeit), CPU vierfach gebremst, API mit 200 ms
Antwortzeit, kalter Cache je Lauf, ein Aufwärmlauf, dann der Median aus drei Läufen. Über dem *Ziel* nur ein Hinweis
im Kommentar, über der *Grenze* rot. Das Ziel ist der Wert aus #1660 (Startseite unter 2 Sekunden am Handy); die
Grenze lässt Platz für den langsameren CI-Rechner und fängt grobe Rückschritte (etwa ein schwerer Import im Start).

| | Ist (23.11.2026, lokal) | Ziel (Hinweis) | Grenze (Fehler) |
| --- | --- | --- | --- |
| LCP Startseite am Handy | 1.860–2.356 ms (Median 2.356 ms) | 2.000 ms | 4.000 ms |
| CLS Startseite am Handy | 0,002 | – | 0,10 |

<!-- goal:home-mobile-lcp-ms 2000 -->
<!-- budget:home-mobile-lcp-ms 4000 -->
<!-- budget:home-mobile-cls-milli 100 -->

Nach den ersten Läufen in der CI werden Ist-Wert und Grenze hier nachgezogen (Wert aus dem Kommentar im PR).

## Bundle

Gemessen wird der **anonyme öffentliche Start**: der Einstieg aus `index.html` und alles, was er statisch (transitiv)
importiert – genau die Dateien, die `dist/index.html` als `<script>` bzw. `<link rel="modulepreload">` lädt. Nachgeladene
Routen-, Saison-, Editor-, Diagramm-, PDF- und QR-Teile zählen nicht mit. Gezählt wird gzip mit fester Stufe 9 aus dem
Vite-Manifest (`dist/.vite/manifest.json`), damit die Zahl auf jedem Rechner gleich ist.

Das Budget-Gate `yarn check:bundle` (`scripts/check-bundle-budget.mjs`) liest Ziel und Grenze aus den Zeilen unten. Es
warnt über dem Ziel und schlägt über der Grenze fehl, ebenso wenn Editor (`editor`), Diagramme (`charts`), PDF (`pdf`) oder QR (`jsQR`)
vorab geladen werden. Es läuft in der CI im Job „Frontend“ direkt nach `yarn build` und in `scripts/local_check.py`.
Außerdem darf keine öffentliche Seite (alle unter `src/pages/public/` sowie die Pflicht-Seiten Registrierung, Mitglied
werden, Profil, Events und Turniere) diese Chunks statisch erreichen. Kleine Bibliotheken, die Editor bzw. Diagramme und
anderer Code gemeinsam nutzen (clsx, use-sync-external-store), sammelt dafür die Gruppe `vendor-shared` in
`vite.config.mjs` ein.
Seiten-CSS, das nur nachgeladene Seiten brauchen, steht ebenfalls nicht im Start-CSS (`PAGE_ONLY_CSS`, #2511): Es liegt
in einer eigenen Datei, die jede Datei mit diesen Klassen selbst importiert, und kommt so mit dem Chunk der Seite, bevor
sie zeichnet. Bisher gilt das für den Matchplan der Verwaltung (`.mp-…`, `pages/admin/tournament/matchplan/matchplan.css`).

**Ziel und Grenze:** Das *Ziel* ist der Wert, auf den wir hinarbeiten; liegt der Start darüber, meldet das Gate nur eine
Warnung (in GitHub Actions als `::warning::`). Die *Grenze* ist hart: darüber schlägt der Build fehl. Der kleine Abstand
dazwischen fängt gewöhnliches Wachstum ab, ohne dass jede Kleinigkeit die CI rot macht – lässt aber keinen schweren
Baustein unbemerkt durch. Nach jedem Abspeck-Schritt werden Ist-Wert, Ziel und Grenze hier nachgezogen (die Grenze
etwa 2–3 % über dem neuen Ist-Wert), damit Gewonnenes nicht still wieder verloren geht.

| | Ist (18.12.2026, #2417) | Ziel (Warnung) | Grenze (Fehler) |
| --- | --- | --- | --- |
| Start-JS gzip | 274.498 Bytes | 290.000 Bytes | 295.000 Bytes (seit #2650, vorher 305.000) |
| Start-CSS gzip | 61.755 Bytes | – (siehe nächste Schritte) | 63.500 Bytes (seit Tailwind 4, #2417, vorher 60.500) |

<!-- goal:startup-js-gzip 290000 -->
<!-- budget:startup-js-gzip 295000 -->
<!-- budget:startup-css-gzip 63500 -->

**Tailwind 4 (#2417):** Das Start-CSS wuchs von 59.145 auf 61.755 Bytes gzip (roh 342 → 384 KB). Ursache: Tailwind 4 baut die
Verläufe über zusätzliche `--tw-gradient-*`-Eigenschaften, dazu 79 `@property`-Blöcke. Den `color-mix()`-Rückfall (390 Blöcke, 60 KB roh)
entfernt `postcss.config.js` schon wieder; ohne diesen Schritt läge das CSS bei 64.257 Bytes. Die Grenze liegt etwa 2,8 % über dem
neuen Ist-Wert.

- Neue Admin-, Editor-, Chart-, TV- oder Display-Features werden lazy geladen.
- Tiptap, Charts, QR/Display und schwere Admin-Tabellen duerfen nicht unnoetig in den anonymen Public-Startpfad rutschen.
- Teile, die nur angemeldet oder nur bei einem Ereignis gebraucht werden (Glocke, Zeremonien, Kronen-Feier, Abstimmung),
  laden erst dann (`lazyPage` aus `lib/chunkReload`). Ein Hörer für Ereignisse bleibt dabei im Start, nur die Anzeige lädt nach.
  Bausteine im Hintergrund (Zeremonie, Glocke, Kronen-Feier, „Heute im Einsatz“) laden mit `{ optional: true }` und in
  einer stillen `OptionalBoundary`: fehlt die Datei nach einem Deploy, fallen sie weg, statt die Seite neu zu laden.

### Messung 15.11.2026 (#936)

| | vorher (main 100264a9f) | nachher |
| --- | --- | --- |
| Start-JS gzip (Stufe 9) | 624.378 Bytes in 105 Dateien | 297.177 Bytes in 46 Dateien (nach main 66bae9f7d: 297.364 in 45) |
| Start-CSS gzip (Stufe 9) | 64.122 Bytes | 60.590 Bytes |
| LCP Startseite / Album (Labor, Median aus 5) | 7,06 s / 7,26 s | 4,06 s / 4,58 s |
| CLS Startseite / Album | 0,002 / 0,002 | 0,002 / 0,002 |
| INP Menü auf / zu, Startseite / Album | 80 ms / 72 ms | 80 ms / 104 ms (Streuung je Lauf 56–184 ms) |

Labor: gebautes `dist` hinter einem gzip-Server wie nginx, Chromium headless mit Playwright, je Lauf neuer Kontext
(kalter Cache, Service Worker gesperrt), Netz wie Lighthouse „Slow 4G“ (150 ms RTT, 1,6 Mbit/s), CPU 4-fach gebremst,
Handy 390 × 844 mit DPR 2, API mit 200 ms Antwortzeit und Inhalten wie in `e2e/home-motion.spec.js`, Album mit 24 Fotos.
Echte Geräte und echte Daten liefern andere absolute Werte; der Vergleich vorher/nachher ist unter gleichen Bedingungen.

Treiber vorher: `manualChunks` ordnete React dem Chunk `charts` und `jsx-runtime` dem Chunk `editor` zu (eine Gruppe zieht
ihre Abhängigkeiten mit), darum lud jeder Start Editor (141 KB gzip) und Diagramme (109 KB gzip) vorab. Seit #936 stehen
in `vite.config.mjs` feste Gruppen mit Vorrang (`codeSplitting.groups`, React zuerst). Danach: Zeremonie-Host mit
Abzeichen und Motiven, Glocke, Kronen-Feier, Abstimmungs-Popup und die Karten „Heute im Einsatz“ laden bei Bedarf.

Schon vorher bei Bedarf und unverändert: PDF-Betrachter (`pdfjs-dist`, `lib/pdfViewer.js`), QR-Leser (`jsqr`,
`QrScanner.jsx`), alle Saison-Inhalte (Advent, Halloween, Weihnachten … über `seasons/registry.js`) samt ihrem CSS.

### Messung 18.11.2026 (#2511)

| | vorher (main 3946d18df) | nachher (nach main ad250ac29) |
| --- | --- | --- |
| Start-JS gzip (Stufe 9) | 300.025 Bytes in 48 Dateien | 287.419 Bytes in 48 Dateien |
| Start-CSS gzip (Stufe 9) | 61.928 Bytes in 2 Dateien | 58.805 Bytes in 2 Dateien |

Treiber: `PublicLayout` zog mit `motion` den vollen Satz von framer-motion in den Start, obwohl nur das Handy-Menü ein-
und ausblendet (jetzt `m` mit `LazyMotion` und `domAnimation`, −12,6 KB). Das CSS des Matchplans der Verwaltung
(Turnier, Stationen, Spielwochen der Staffel-Seite) stand in `index.css` und liegt jetzt in `matchplan.css` (−3,1 KB).

### Messung 01.12.2026 (#2650)

| | vorher (main 5737260c2) | nachher |
| --- | --- | --- |
| Start-JS gzip (Stufe 9) | 299.136 Bytes in 47 Dateien | 287.058 Bytes in 47 Dateien (nach main 8d07ed9c0 und dem Review: 287.683 in 48) |

Seit #2511 war der Start mit neuen Funktionen (Suche nach Seiten #1237 u. a.) wieder über das Ziel gewachsen. Nachgeladen:

- Suchdialog (`GlobalSearchDialog`): Treffer, Antworten der FAQ, Pfeiltasten und Fokusfalle laden beim ersten Öffnen,
  beim Zeigen auf die Lupe (oder Fokus) vorab. Lupe, Strg+K und `/` bleiben im Start (`GlobalSearch`), ebenso Rahmen und
  Ruhe-Ansicht: Bis der Dialog da ist, steht dasselbe Fenster als Platzhalter, und was man tippt, landet im Suchbegriff.
- Kasten des Kalender-Abo-Hinweises (`CalendarHintCard` samt `lib/myCalendar` und `lib/calendar`) und der Frage nach
  Browser-Benachrichtigungen (`WebPushHint`): laden, wenn der Hinweis kommt; die Hörer bleiben im Start.
- Erfolge-Nachholen (`AchievementCatchUp`): nur angemeldet. Die alten Adressen der Spielseite (`GameLegacyRedirect`)
  laden mit der Verwaltung - der Start brauchte `lib/gameForm` nur dafür.
- Startseite: Live-Streams, Clips und Jahreswertung (`LiveStreamSlider`, `TwitchClips`, `SeasonPassWidget`) holen ihre
  Daten selbst und stehen erst mit Daten da; sie laden mit der Startseite nach.

Saison-Deko (Schnee, Advent), Zeremonie-Warteschlange und `ConfirmDialog` bleiben unverändert im Start.

### Messung 16.12.2026 (#3119)

| | vorher (main 922be2f2) | nachher |
| --- | --- | --- |
| Start-JS gzip (Stufe 9) | 294.519 Bytes in 48 Dateien | 289.464 Bytes in 48 Dateien |
| Start-CSS gzip (Stufe 9) | 60.524 Bytes in 2 Dateien (über der Grenze) | 58.081 Bytes in 2 Dateien |

Seit #2650 war der Start wieder über das Ziel gewachsen, mit dem Warenkorb (#3105, +240 Bytes JS, +43 Bytes CSS) lag
das CSS über der Grenze. Der Warenkorb selbst lädt schon nach. Nachgeladen wird jetzt der Liga-Hinweis der Startseite
(`HomeLeaguePromo`): Er steht nur, solange eine Anmeldung offen ist, und brachte Emblem (`LeagueLook`), `lib/leagueLook`,
die ganze `lib/leagueApplications` und das Liga-CSS (`league.css`) in den Start. Die Zeile „Startplätze frei“, die
`lib/leagueHome` für „Nächste Termine“ braucht, liegt dafür in `lib/leagueSeats.js`. Das Liga-CSS kommt seitdem mit
jeder Seite, die `LeagueLook` lädt (Ligaseiten, Verwaltung der Liga, der Hinweis selbst).

### Messung 17.12.2026 (#2417, framer-motion 15)

| | vorher (main ff376cee, framer-motion 12.43) | nur Paket angehoben | nachher |
| --- | --- | --- | --- |
| Start-JS gzip (Stufe 9) | 290.731 Bytes in 46 Dateien | 299.260 Bytes in 46 Dateien (über der Grenze) | 274.498 Bytes in 48 Dateien |
| alle JS-Dateien gzip | 3.307.417 Bytes | 3.324.158 Bytes | 3.327.303 Bytes |

In framer-motion 15 ist der Satz `domAnimation` rund 8 KB gzip größer (Beschleunigung über WAAPI). Er lädt darum nicht
mehr mit dem Start: `PublicLayout` gibt `LazyMotion` eine Funktion, die `lib/motionFeatures.js` per `import()` holt.
Er lädt gleich nach dem ersten Zeichnen; wer das Handy-Menü davor öffnet, sieht es ohne Gleiten.

### Bewusste Ausnahmen im Start

Diese Teile stehen absichtlich im Start (gzip, gerundet):

- `react-dom`/`react` (rund 67 KB): ohne geht nichts.
- `framer-motion` (rund 9 KB, seit #2417 nur `m`, `LazyMotion`, `MotionConfig` und `AnimatePresence`): Das Handy-Menü
  nutzt `m` mit `LazyMotion`, den Satz `domAnimation` lädt es nach (`lib/motionFeatures.js`, seit #2511 war er im Start).
  Ziehen und Layout-Bewegung (Projection) laden erst mit Seiten, die `motion` selbst importieren. Im Start bitte kein
  volles `motion` und kein statisches `domAnimation` - sonst kommen sie zurück.
- `axios` samt `lib/api.js` (rund 24 KB): jede Seite lädt Daten darüber.
- `react-router` (rund 14 KB) und `sonner` (rund 9 KB, Hinweise).
- Startseite (`HomePage` mit ihren Abschnitten) und `PublicLayout`: bleiben im Start, damit `/` ohne zusätzliche Runde
  zum Server zeichnet. Ausgenommen sind Abschnitte, die ohnehin erst mit eigenen Daten erscheinen (seit #2650).
- Saison-Rahmen (`SeasonStage`, `SeasonContext`, `sky`, `audio`, rund 10 KB): entscheidet, ob eine Saison läuft; die
  Inhalte selbst laden nach.

### Mögliche nächste Schritte

- CSS: `src/index.css` enthält weiter Regeln einzelner Seiten (Map-Veto live, Podium, Platzierung, Mitgliedskarte,
  Kronen, Seltenheits-Rahmen …). Sie in die CSS-Dateien der Seiten zu verschieben, verkleinert den Start, ändert aber die
  Reihenfolge der Regeln und braucht darum einen Vergleich der Optik je Seite. Vorsicht beim Map-Veto: `.tls-veto-card--live`
  ergänzt Regeln aus dem nachgeladenen `maps.css` mit gleicher Gewichtung - nach dem Umzug hinge das Ergebnis von der
  Ladereihenfolge ab. Tailwind liest Testdateien seit #936 nicht mehr mit.
- Gleiche CSS-Blöcke zusammenzufassen spart gzip kaum etwas: gzip packt Wiederholungen ohnehin klein (#2511: die
  Winkel-Blöcke in `styles/system.css` zusammengelegt, +14 Bytes).

## Bilder

- Public-Karten nutzen feste Aspect-Ratios und `LazyImg`.
- Above-the-fold-Bilder bekommen nur gezielt `priority`; Listenbilder bleiben lazy.
- `sizes` folgt der echten Spaltenbreite (Galerie: `lib/gallerySizes.js`, nachgerechnet bei 390, 640, 768 und 1280 px).
- Uploads bleiben PNG/JPG/WebP-kompatibel und werden client- oder serverseitig optimiert.
- Alt-Texte sind fuer inhaltliche Bilder Pflicht; dekorative Bilder bleiben leer.
- Shop-Produktseite (#1712): die Vorschau des Druckbilds steht in einem quadratischen Rahmen fester Größe (kein CLS),
  das PNG kommt höchstens 900 px breit vom Server und wird erst nach einer Tipp-Pause (450 ms) neu geholt; je Konto
  gedrosselt. Größentabelle und Vorschau liegen im nachgeladenen Teil der Shop-Seiten, nicht im Start.
- Shop-Galerie (#1712): das große Bild steht in einem quadratischen Rahmen (kein CLS) und lädt sofort, die
  Vorschaubilder (80 px) und die Großansicht (`sizes="92vw"`, höchstens die 1600er) erst bei Bedarf; der Server bietet
  WebP in 480/960/1600 px an. In der Liste lädt das Titelbild der ersten drei Produkte sofort, der Rest beim Scrollen.

## API

- Listenendpunkte liefern moeglichst kompakte Kartendaten.
- Detaildaten, Chat, Reports, Editor-Metadaten und Admin-Hilfsdaten werden separat geladen.
- Listen sollten paginierbar oder limitiert bleiben, sobald sie potenziell stark wachsen.

## Pruefung

- `yarn build` und danach `yarn check:bundle`: Start-JS und Start-CSS gegen Ziel und Grenze oben, mit den größten Dateien.
- Bei visuellen Layout-Aenderungen kleine und grosse Mobile-Viewports pruefen.
- Bei Performance-Arbeiten Startseite, Turnierdetail, Newsdetail und Eventdetail priorisieren.
