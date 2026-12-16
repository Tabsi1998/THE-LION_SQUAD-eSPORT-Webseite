# Löwen-Rang neu: Entwurf (#2755)

Entwurf für den Umbau des Löwen-Rangs: **ein** Rahmen überall, Rang-Aufstieg mit Schmieden, Prestige mit Wirkung.
Das hier ist **nur Gestaltung** (Bilder und eine statische HTML-Datei). Den Code baut danach ein Entwickler.
Grundlage ist die Beschreibung in #2755 (Drehbuch der abgenommenen Demo vom 01.12.2026). Die Demo selbst lag nicht
vor. Wo das Issue nichts festlegt, steht hier ein **Vorschlag**.

Quelle: [`docs/assets/loewen-rang-neu/entwurf.html`](../assets/loewen-rang-neu/entwurf.html). Sie nutzt die echten
Rahmen (`frontend/public/assets/loewen-rang/`), die Ring-Geometrie (`loewenRangRing.json`) und dieselbe Rechnung wie
`frameFit`. WebGL braucht http, deshalb über einen lokalen Server öffnen:

```bash
python -m http.server 8765   # im Repo-Wurzelordner
# http://localhost:8765/docs/assets/loewen-rang-neu/entwurf.html?s=aufstieg&r=12
```

Ansichten: `?s=rahmen`, `?s=aufstieg&r=2…12` (`&t=0.5` hält an, `&gl=0` ohne WebGL, `&calm=1` Bewegung
reduzieren), `?s=level`, `?s=prestige`, `?s=fps`. `&clean=1` blendet die gelben Anmerkungen aus.
Fotos sind Platzhalter mit Initialen, Namen sind Testdaten.

## 1. Ein Rahmen überall

| Desktop (1440 px) | Handy (390 px) |
| --- | --- |
| ![Rahmen Desktop](../assets/loewen-rang-neu/d-rahmen.png) | ![Rahmen Handy](../assets/loewen-rang-neu/m-rahmen.png) |

- Eine Komponente (Vorschlag: `LoewenRahmen`) ersetzt alle Avatar-Rahmen: Profil, Start, Listen, Chat, Podest,
  Kopfzeile, Erwähnungen. `LevelAvatarFrame` geht darin auf.
- Flächen wie bisher: Profil 285 (Handy 220), Karte 150, Liste 92, Podest 64. Neu: **40 px ist die Grenze.**
- **Unter 40 px:** keine Grafik. Ein geschlossener Ring in Rangfarbe (8 % der Fläche, mindestens 2 px) um das Foto,
  unten rechts ein Schild mit der Level-Zahl (dunkle Ziffer auf Rangfarbe, Rajdhani). Der Ring ist **kein**
  Fortschritt.
- Keine XP-Leiste und kein Ring-Balken um den Rahmen. Der Fortschritt steht nur im Profil als Rauten im Schild.
- Zugänglicher Name wie bisher: „Level n, Rang Name“ (plus „, Prestige n“).

**Rangfarben** (Kante beim Schmieden, Lichtring, Ring unter 40 px). Abgeleitet aus den Materialfarben der Signatur.
Alle haben mit dunkler Ziffer `#0A0A0A` mindestens 4,5 : 1:

| Rang | Farbe | Rang | Farbe | Rang | Farbe |
| --- | --- | --- | --- | --- | --- |
| 1 Jungtier | `#B9C3CF` | 5 Silbermähne | `#CFE8FF` | 9 Schwingen | `#FFE9A8` |
| 2 Fährte | `#8CC8E6` | 6 Goldmähne | `#FFD700` (honor) | 10 Obsidian | `#FF6A2A` |
| 3 Rudel | `#E58A4C` | 7 Löwenhaupt | `#FF9F43` | 11 Sonnenlöwe | `#FFC83D` |
| 4 Jäger | `#D08A4E` (bronze) | 8 Brüller | `#FFB347` | 12 Löwenkönig | `#23AAE1` (brand) |

## 2. Rang-Aufstieg mit Schmieden

Bildfolge bei 0,12 · 0,30 · 0,39 · 0,47 / 0,53 · 0,62 · 0,74 · 0,97 der Dauer (links oben nach rechts unten).

**Rang 3 → 4 Jäger** (ab hier Funken)
![Aufstieg Rang 4](../assets/loewen-rang-neu/aufstieg-4.png)

**Rang 6 → 7 Löwenhaupt** (ab hier Stoß)
![Aufstieg Rang 7](../assets/loewen-rang-neu/aufstieg-7.png)

**Rang 8 → 9 Schwingen** (ab hier Anhalten und Strahlen)
![Aufstieg Rang 9](../assets/loewen-rang-neu/aufstieg-9.png)

**Rang 11 → 12 Löwenkönig** (Name Buchstabe für Buchstabe)
![Aufstieg Rang 12](../assets/loewen-rang-neu/aufstieg-12.png)

**Handy 390 px, Rang 12**
![Aufstieg Rang 12 Handy](../assets/loewen-rang-neu/aufstieg-m12.png)

**Ohne WebGL (CSS-Wechsel) und „Bewegung reduzieren“ (400 ms Überblendung)**
![Ohne WebGL und Bewegung reduzieren](../assets/loewen-rang-neu/aufstieg-ohne-webgl.png)

### Drehbuch

Dauer `D = 1500 ms + Rang × 182 ms`. Phasen als Anteil von `D`:

| Phase | Anteil | Was passiert |
| --- | --- | --- |
| Vorspannung | 0 – 0,36 | Kamera fährt heran (Skalierung 1 → 1,14, ease-out), Glühen in Rangfarbe steigt (ease-in). Ab Rang 4 laufen 22 Funken spiralförmig zur Mitte. |
| Anhalten (ab Rang 9) | 0,36 – 0,42 | Alles steht still, nur das Glühen hält. Wird aus der restlichen Zeit genommen, `D` bleibt gleich. |
| Höhepunkt | 0,36 – 0,62 | Lichtring dehnt sich aus (0,55 → 1,5, blendet aus). **Shader schmiedet** den neuen Rahmen von unten nach oben (0,38 – 0,62). Ab Rang 7 Stoß (Druckwelle + 3 px Rütteln, abklingend), ab Rang 9 Strahlen (drehen 18°, blenden im Nachklang aus). |
| Enthüllung | 0,62 – 0,84 | Kamera zurück, der Rahmen federt nach (Feder: `1 − e^(−6x)·cos 9x`). Text gestaffelt: „Neuer Rang“, Name, „Rang n · ab Level x“. Beim Löwenkönig kommt der Name Buchstabe für Buchstabe (je 25 % der Phase, versetzt). |
| Nachklang | 0,84 – 1 | Ein Glanz läuft über den Rahmen (maskiert auf die Grafik), danach blendet „Weiter“ ein. |

| Aufstieg | 1→2 | 2→3 | 3→4 | 4→5 | 5→6 | 6→7 | 7→8 | 8→9 | 9→10 | 10→11 | 11→12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dauer (ms) | 1864 | 2046 | 2228 | 2410 | 2592 | 2774 | 2956 | 3138 | 3320 | 3502 | 3684 |

### Schmiede-Shader

Im Entwurf als `FS` in `entwurf.html` (WebGL 1, ein Vollbild-Viereck, zwei Texturen):

- Die Front läuft von unten (`y = −0,08`) nach oben (`y = 1,08`) und wackelt mit Rauschen (± 4,5 %) wie flüssiges
  Metall.
- **Unter** der Front steht der neue Rahmen. Frisch geschmiedet ist er heiß (Mischung Rangfarbe / Weißglut) und kühlt
  über 22 % der Höhe auf seine Farbe ab.
- **An** der Front liegt eine glühende Kante in Rangfarbe mit weißem Kern (`exp(−|y − front| · 46)`). Sie ist auf die
  Alpha-Fläche beider Rahmen begrenzt und glüht nicht im Leeren.
- **Über** der Front glüht der alte Rahmen kurz vor der Front aus (dunkler, Rangfarbe drüber).
- Die alte Grafik wird vorher auf die Fläche der neuen umgerechnet (anderes Loch, anderer Versatz), damit das Foto
  nicht springt.

### Technik (aus dem Issue, im Entwurf so gebaut)

- Animiert werden nur `transform` und `opacity` (DOM-Ebenen). Der Shader zeichnet in eine eigene Leinwand.
- Bilder vorher mit `img.decode()` laden. Leinwand mit DPR höchstens 2.
- Shader, Texturen und Ebenen beim Laden **einmal unsichtbar zeichnen** (`draw(0)` + `gl.finish()`), damit der
  Höhepunkt nicht ruckelt.
- Am Ende `WEBGL_lose_context.loseContext()`.
- **Ohne WebGL** (kein Kontext oder Fehler beim Kompilieren): CSS-Wechsel. Der alte Rahmen blitzt weg (skaliert
  1 → 1,08, blendet aus), der neue rastet ein (1,12 → 1). Alles andere bleibt.
- **Bewegung reduzieren:** 400 ms Überblendung alt → neu, Text blendet mit ein. Keine Kamera, keine Funken, kein
  Shader.

## 3. Level-Aufstieg im Rang (`levelBurst`)

| Desktop | Handy |
| --- | --- |
| ![Level Desktop](../assets/loewen-rang-neu/d-level.png) | ![Level Handy](../assets/loewen-rang-neu/m-level.png) |

700 ms, kein Rahmenwechsel: Die nächste Raute springt auf (weiß, Skalierung 1,35 → 1). Dazu ein Puls in Rangfarbe
um den Rahmen und 6–10 Teilchen. Die Teilchenzahl steigt mit dem Rang. Art je Rang (Vorschlag, passt zur Signatur):
Funkenschlag, Pfotenabdruck, Glutstoß, Krallenspur, Frosthauch, Goldstaub, Flammenzunge, Schallring, Lichtfeder,
Lavariss, Sonnenfunke, Blitzfunke. Bild zeigt den Höhepunkt (ca. 250 ms). Mit „Bewegung reduzieren“ nur die Raute.

## 4. Prestige mit Wirkung

| Desktop | Handy |
| --- | --- |
| ![Prestige Desktop](../assets/loewen-rang-neu/d-prestige.png) | ![Prestige Handy](../assets/loewen-rang-neu/m-prestige.png) |

Jede Stufe behält alles von davor. Sichtbar auf Profil, Start, Listen und Chat:

| Stufe | Am Rahmen (ab 64 px) | Name in Listen und Chat | Nutzen (Vorschlag) |
| --- | --- | --- | --- |
| 1 Sternenkranz | Sterne (Anzahl = Stufe) auf einem Bogen unten um den Rahmen, links und rechts vom Level-Schild. Ersetzt die Sterne im Schild. | goldener Stern vor dem Namen | +5 % XP auf Events der laufenden Saison |
| 2 Nordlicht | Nordlicht-Band (Grün, Cyan, Violett, weich) hinter Rahmen und Profilkopf | – | neue Bannerfarbe frei |
| 3 Rudelzeichen | eigenes Zeichen unten rechts am Rahmen (Pfote, Krone, Kralle …, Auswahl im Profil) | Zeichen nach dem Namen | darf Rudel-Abzeichen im Team vergeben |
| 4 Auftritt | – | Name in Hell-Gold `#FFE7A0`. Beim ersten Erscheinen in Chat oder Lobby läuft einmal eine Lichtkante über die Zeile, dazu die Systemzeile „… ist da“ (einmal je Tag). | Begrüßung |
| 5 Legende | Legenden-Aura (Gold/Cyan-Kranz) um den Löwenkönig-Rahmen | Name im Legenden-Verlauf (Hellgold → Weiß → Hellcyan). Listen: goldene Kante links. | Start: Reihe „Legenden des Vereins“ |

Regeln:
- Unter 64 px kein Kranz und kein Zeichen am Rahmen, unter 40 px auch keine Aura. Dort trägt der **Name** das
  Prestige (Stern, Zeichen, Farbe).
- Bewegung nur im Profilkopf (Kranz glitzert, Nordlicht wogt langsam, Aura dreht 1× in 20 s). Listen und Chat
  bleiben still. „Auftritt“ läuft einmal beim Erscheinen. Mit „Bewegung reduzieren“ alles still.
- Verlaufs-Namen nur in heller Schrift auf dunklem Grund (mindestens 4,5 : 1 an der dunkelsten Stelle).
- Der **Nutzen** je Stufe ist ein Vorschlag. Fabian entscheidet, was davon kommt (XP-Bonus und Rechte berühren das
  Backend).

## 5. Bildrate

`?s=fps` spielt alle 11 Aufstiege nacheinander und misst die Abstände der Bilder (`requestAnimationFrame`).
Gemessen headless auf dem KI-Server (Chromium, **ohne Grafikkarte**, WebGL über SwiftShader in Software):

| Weg | Bilder/s | schlechtestes Bild |
| --- | --- | --- |
| WebGL | 7,9 – 12,7 | 150 – 317 ms |
| CSS-Wechsel (`&gl=0`) | 8,3 – 15,8 | 150 – 517 ms |

**Ehrlich:** Auch der CSS-Weg schafft dort keine 60 Bilder/s. Die Zahl zeigt also die Grenze des Servers ohne GPU,
nicht die des Entwurfs. Die Abnahme „60 Bilder/s bei allen 11 Aufstiegen“ muss der Entwickler mit GPU messen
(`--use-gl=egl` oder echter Rechner). Falls es knapp wird, sind die teuersten Ebenen die großen weichen Verläufe mit
`mix-blend-mode: screen` (Glühen, Strahlen) und die Strahlen-Maske. Die lassen sich als vorgerechnetes Bild statt als
Verlauf zeichnen.

## Offen für den Umbau

- Teilen-Bild, Hilfe und Handbuch (Gesamtpaket aus dem Issue) sind hier nicht gestaltet. Sie folgen dem Rahmen und
  den Rangfarben von oben.
- App als eigenes Paket danach. Die Werte (Farben, Phasen, Dauer) gelten dort genauso.
- Die Rangfarben sind neu. Sie gehören in `lib/loewenRang.js` **und** `mobile/src/lib/loewenRang.ts` (gemeinsamer
  Fall-Test).
