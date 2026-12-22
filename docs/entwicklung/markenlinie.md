# Markenlinie auf der Website: Bestandsaufnahme und Entscheidungen (#2784)

Die Markenlinie vom 02.12.2026 (Nextcloud, „02 Marke/Markenlinie.md“, Zusammenfassung in
[`docs/UEBERGABE.md`](../UEBERGABE.md)) gilt für Stream, Social Media, Discord,
Druck und Hintergründe. Diese Seite hält fest, wo die Website davon abweicht, was der Betreiber schon entschieden hat
und was noch offen ist. **Umgebaut wird erst nach Freigabe**, je Bereich ein eigener PR.

Stand: `main` vom 22.12.2026, aus dem Code gezählt (ohne Tests). „Treffer/Dateien“.

## Entscheidungen

| Datum | Frage | Entscheidung |
| --- | --- | --- |
| 07.12.2026 | Gold ganz raus oder nur aus Markenflächen? | **Nur aus Logo- und Werbeflächen.** Für Verein und Mitglied bleibt Gold (Datums-Kachel #1318, Platzhalter-Krone #1319). |
| 07.12.2026 | Schrift auch in der App? | **Nein.** Die App behält die Schrift des Handys, bekommt aber den dunklen Grund. |
| 17.12.2026 | Grund #16191D auf der Website? | **Variante A: bleibt wie heute** (#0A0A0A, Karten #121214). Anthrazit wird nicht umgesetzt. |
| offen | Schrift Asap auf der Website | „separat“ – noch keine Freigabe. |
| offen | Türkis nur als Akzent | „separat“ – noch keine Freigabe. |

## Schrift

| Bereich | Heute | Fundstellen | Markenlinie |
| --- | --- | --- | --- |
| Web (öffentlich, Mitglieder) | Bühne Unbounded 700/800, Text Outfit 400–800, Zahlen Rajdhani 600/700 | `styles/system.css` (`--tls-font-stage`, `--tls-font-text`, `--tls-font-num`), `index.css` (Grundschrift, `.font-heading`), `fonts.css`, `index.html` (Vorabladen). Unbounded 21/9, Outfit 24/8, Rajdhani 33/11, `font-heading` 42/19 | Asap 600–700 / 400–500, Rajdhani nur Zahlen |
| Verwaltung | wie Web, nur über die Rollen | Rajdhani 3/1 | wie Web |
| TV (`pages/display`) | Unbounded über `font-heading` 14/5; `lib/tvType.js` misst Zeilenlängen an Outfit 600 | | Zeilenmaß nach dem Wechsel neu messen |
| Druckansicht im Browser | Outfit | `pages/print`, `styles/printView.css` | Asap |
| PDFs und Druck-PDFs | **schon Asap und Rajdhani** | `services/pdf_style.py`, `print_kit.py`, `print_layouts.py`, `backend/assets/print/Asap-*.ttf` | erfüllt |
| Teilen-Bilder | Saira Condensed (Namen, Zahlen), Outfit (Text) | `services/share_image.py`, `backend/static/fonts` | offen, eigener PR |
| Gamertag-Shop | Outfit als wählbare Schrift | `services/shop_gamertag.py` | Produktschrift, nicht Marke – bleibt |
| Mails | Arial/Helvetica | `backend/email_service.py` | Mailprogramme laden keine eigenen Schriften – bleibt |
| App | Schrift des Handys, Rajdhani für Zahlen | `mobile/src/theme.ts` | bleibt (Entscheidung 07.12.) |

Für den Wechsel auf der Website fehlt noch eine Web-Datei: `scripts/build_web_fonts.py` holt heute nur Outfit,
Unbounded und Rajdhani. Asap gibt es als variable Datei (`@fontsource-variable/asap`), eine Datei für alle Stärken
wie heute bei Outfit. Danach
`fonts.css`, `index.html`, die drei Rollen in `system.css` und `fonts.test.js`/`e2e/fonts.spec.js` umstellen.
Asap läuft schmaler als Unbounded: Seitentitel und TV-Folien vorher im [Bildvergleich](bildvergleich.md) prüfen.

## Grundfarben

| Bereich | Heute | Fundstellen |
| --- | --- | --- |
| Web | `--tls-surface-0..3` #0A0A0A, #121214, #18181C, #1F1F24 | #0A0A0A direkt 378/188, #121214 3/3 |
| Verwaltung | dieselben Stufen | #0A0A0A direkt 487/175 |
| App | `surfaces.base` #0A0A0A, `surface` #121212 | `mobile/src/theme.ts`, #0A0A0A 8/6 |
| Druck-PDFs | schon Anthrazit („Tirol Luxe“) | `print_layouts.py` |

Entschieden: bleibt (Variante A). Kein Umbau nötig. Die vielen direkten #0A0A0A-Stellen bleiben Altlast für die
Flächen-Regel aus dem [Design-System](design-system.md).

## Gold

| Bereich | Heute | Bedeutung | Nach der Entscheidung vom 07.12. |
| --- | --- | --- | --- |
| Logo (`Logo.jsx`, `SmartLogo.jsx`, `LogoSurfaces.jsx`, `LionArt.jsx`, `BrandingHead.jsx`) | kein Gold | – | erfüllt |
| Druck: Flyer, Plakat, Aufsteller (`print_layouts.py`, `print_kit.py`) | kein Gold | – | erfüllt |
| Discord-Stil (`discord_style.py`) | Gold für Sieg, Ergebnis, Preis | Ehre | bleibt |
| Web: Rolle `honor` | 521/114, dazu #FFD700 direkt 79/23 | Platz 1, Pokal, Mitgliedschaft (#1305) | bleibt |
| Verwaltung: Rolle `honor` | 180/40 | wie Web | bleibt |
| App | `honor` 112/45, #FFD700 34/23 | wie Web | bleibt |
| Teilen-Bilder, Liga-Banner (`share_image.py`, `league_rank_banner.py`) | Gold nur für Platz 1 | Ehre | bleibt |
| PDF-Urkunden (`pdf_style.py`, `GOLD_HEX`) | Gold für Platz 1 und Rang-Rahmen | Ehre | bleibt |

**Offen, braucht ein Ja vom Betreiber:** Auf der Sponsorenseite (`SponsorsPage.jsx`, `PartnersPage.jsx`) und bei den
„Ansprechpartnern“ auf der Startseite (`HomePage.jsx`) leuchten Karten golden (`tls-card--gold`, `tierColor.gold`).
Bei den Sponsoren ist Gold der Name eines Pakets, bei den Ansprechpartnern steht es für den Verein. Ob das als
„Werbefläche“ gilt, entscheidet der Betreiber. Vorschlag: Sponsor-Paket „Gold“ behält seinen Ton (es ist das Paket),
die übrigen Karten der Sponsorenseite bekommen das Türkis als Kante statt Gold.

## Türkis nur als Akzent

Die Vereinsfarbe #23AAE1 steht seit #2729 überall richtig. Große Türkisflächen gibt es nur bei den Hauptknöpfen
(`tls-btn--primary`, App `buttons.primary`). Ob die Knöpfe bleiben dürfen, ist Teil der offenen Freigabe.

## Nächste Schritte

1. Betreiber gibt Schrift Asap und Türkis-Akzent auf der Website frei (oder nicht) und sagt, ob die Sponsorenseite
   als Werbefläche gilt.
2. Danach je Bereich ein PR mit Vorher/Nachher aus dem Bildvergleich, Release-Zeile und Handbuch:
   Schrift Web und Verwaltung, dann TV, dann Teilen-Bilder.
