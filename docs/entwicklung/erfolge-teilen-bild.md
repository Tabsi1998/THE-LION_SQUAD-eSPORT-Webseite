# Erfolge: die Medaille im Teilen-Bild

Das Teilen-Bild eines Erfolgs (`/api/achievements/share/<id>.png`, 1200×630) zeigt seit #2743 die echte Medaille:
Holz bis Diamant mit dem Motiv der Stufe, das Wappen eines legendären Erfolgs und die Szene eines geheimen. Dasselbe
Bild nutzen die Link-Vorschau, das Discord-Embed „Erfolg der Woche“ und die Gratulation per Direktnachricht.

Die Medaillen sind im Web React-SVG mit Verläufen, Masken, Filtern und CSS. Der Server zeichnet das Bild mit Pillow und
kann kein SVG. Darum werden alle Medaillen einmal vorab gerendert, und zwar mit denselben Bausteinen und derselben CSS
wie im Web. Die Bilder werden eingecheckt.

## Wo was liegt

| Was | Wo |
| --- | --- |
| Plan: welches Bild, welche Ebene, Fingerabdruck, Manifest | `frontend/src/components/achievements/shareArt/markup.jsx` |
| Rendern (Vite-SSR → Chromium → WebP) | `frontend/scripts/render-achievement-art.mjs`, kodiert mit `frontend/scripts/achievement-art-webp.py` (Pillow) |
| Wächter | `frontend/src/components/achievements/shareArt/achievementArt.test.jsx` (Vitest) |
| Bilder und `manifest.json` | `backend/assets/achievement_art/` (nur im Backend-Image, nie unter einer öffentlichen Adresse) |
| Zusammensetzen und Karte | `backend/services/achievement_art.py`, `backend/services/achievement_share.py` |

Holz bis Diamant liegen in drei Ebenen: unter dem Motiv, das Motiv, darüber. So passt jedes Motiv auf jedes Material.
Die Motive sind weiß gerendert, der Server färbt sie in der Farbe des Materials ein. Szenen und Wappen liegen ganz vor.
Hängt das Band eines Wappens am Jahr, schreibt der Server die Zahl selbst. Fehlt ein Bild, zeichnet der Server die Karte
im alten Stil ohne Medaille.

Geheime Szenen sind nur nach ihrer neutralen Kennung (`scene_id`) benannt. Im Frontend-Bündel landet davon nichts,
weil die Website `shareArt/` nicht importiert.

## Wenn der Wächter rot wird

`achievementArt.test.jsx` vergleicht den Plan mit `backend/assets/achievement_art/manifest.json`. Er schlägt an, sobald
sich eine Medaille, ein Motiv, eine Szene, ein Wappen oder `badge.css`/`scenes.css` ändert. Dann:

1. Einmal je Rechner: `cd frontend && npx playwright install chromium`
2. Neu rendern, mit einem Python, das Pillow hat (das venv des Backends):

   ```bash
   cd frontend
   PYTHON=<pfad-zum-backend-venv>/python yarn render:achievement-art
   ```

   Gerendert wird nur, was sich geändert hat. Bilder, die der Plan nicht mehr kennt, fallen weg.
3. Bilder und `manifest.json` unter `backend/assets/achievement_art/` mit einchecken.
4. Gegenprobe: `npx vitest run src/components/achievements/shareArt` ist grün.

`RENDER_VERSION` in `markup.jsx` nur selten anheben. Das ist nur nötig, wenn sich am Rendern selbst etwas ändert
(Ebenen, Größe, Schrift, Kodierung). Danach wird jedes Bild neu erzeugt, und alle Dateien wandern als Änderung durchs Repo.

## Format

WebP: Medaillen, Wappen und Szenen mit `quality=92` und `alpha_quality=100` (Kanten und Schein bleiben sauber), die Motive
verlustfrei, weil der Server sie einfärbt. Zusammen gut 3 MB. `.gitattributes` im Ordner kennzeichnet die Bilder als binär.
