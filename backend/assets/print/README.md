# Druck-Baukasten: Schriften und Logos

Für die Druck-PDFs (#2781, `services/print_kit.py`). Das Backend-Image enthält `frontend/public` nicht, deshalb liegen
die Dateien hier.

| Datei | Herkunft | Lizenz |
| --- | --- | --- |
| `Asap-Regular.ttf`, `Asap-Bold.ttf` | Asap (Omnibus-Type), aus der variablen Schrift als feste Schnitte 400 und 700 erzeugt (`fontTools.varLib.instancer`, Breite 100) | SIL Open Font License 1.1, `OFL-Asap.txt` |
| `Rajdhani-Bold.ttf` | Rajdhani (Indian Type Foundry) | SIL Open Font License 1.1, `OFL-Rajdhani.txt` |
| `tls-wordmark.png`, `tls-mascot.png` | Vereinslogo, gleich wie `frontend/public/assets/brand/` | Eigentum des Vereins |
| `tls-wordmark-paper.png`, `tls-mascot-paper.png` | Papier-Fassung der beiden (#3089): Weiß wird Tinte `#14181D`, Türkis bleibt; Wortmarke 400 px, Maskottchen 600 px hoch. Erzeugt wie `paper_logo()` in `scripts/make_pdf_style_samples.py`. Kopf jedes Listen-PDFs (`pdf_style.PAPER_WORDMARK`) | Eigentum des Vereins |

Asap hat in allen Stärken dieselben Zeichenbreiten – das ist gewollt, keine Fehlerquelle. Die festen Schnitte
brauchen eigene interne Namen, sonst legt reportlab sie zu einer Schrift zusammen.
