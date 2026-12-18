# Discord-Willkommensbild

Festes Banner für die Begrüßungskarte des Webseiten-Bots (MEE6 ablösen, #2251 / #2253). Es steht als
„großes Bild“ (`image.url`) unter der Karte. Name und Avatar kommen **nicht** ins Bild: Der Bot setzt sie
schon als Titel („Willkommen, {name}!“) und als Bild rechts (`{avatar}`). So bleibt das Bild statisch, wird
von Discord zwischengespeichert und braucht keinen Bild-Renderer im Backend.

![Vorschau der Begrüßungskarte mit Banner](../assets/discord/willkommen-vorschau.png)

*Vorschau mit Testdaten (Paula, Nr. 412), nachgebaut im Discord-Dunkelmodus. Das Maskottchen steht hier für den Avatar.*

## Datei

| Was | Pfad |
| --- | --- |
| Bild (1200 × 400, PNG) | [`frontend/public/assets/discord/willkommen-1200x400.png`](../../frontend/public/assets/discord/willkommen-1200x400.png), live unter `{origin}/assets/discord/willkommen-1200x400.png` |
| Quelle (HTML) | [`docs/assets/discord/willkommen-1200x400.html`](../assets/discord/willkommen-1200x400.html) |

## Gestaltung

- Farben aus `design_guidelines.json`: Grund `#0A0A0A` bis `#0D1F29`, Vereinsblau `#23AAE1`, Text `#FFFFFF` / `#A1A1AA`.
- Schriften der Website: Unbounded 800 (Vereinsname), Rajdhani 600/700 (Zeilen darüber und darunter).
- Maskottchen `tls-mascot.png` rechts, Schrift links. Kein Text in den äußeren 40 px, damit nichts abgeschnitten wird.
- Lesbar ab etwa 400 px Breite (so klein zeigt Discord das Bild auf dem Handy).

## Einbinden

Vorschlag für die Vorlage `welcome_card` in `backend/services/discord_design.py`: ein Platzhalter für das
Bild, damit Admins es in der Gestaltung tauschen oder abschalten können.

```python
"banner": ("Willkommensbild", "url", "{origin}/assets/discord/willkommen-1200x400.png"),
# in "default":
"image": {"url": "{banner}"},
```

## Neu erzeugen

Die HTML-Datei im Browser mit 1200 × 400 öffnen und einen Screenshot machen, zum Beispiel mit Playwright:

```python
page.set_viewport_size({"width": 1200, "height": 400})
page.goto("file:///…/docs/assets/discord/willkommen-1200x400.html")
page.screenshot(path="frontend/public/assets/discord/willkommen-1200x400.png")
```
