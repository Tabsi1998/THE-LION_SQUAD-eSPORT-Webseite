# Markenlinie auf der Website: Bestandsaufnahme und Entscheidungen (#2784)

Die Markenlinie vom 02.12.2026 (Nextcloud, „02 Marke/Markenlinie.md“, Zusammenfassung in
[`docs/UEBERGABE.md`](../UEBERGABE.md)) gilt für Stream, Social Media, Discord,
Druck und Hintergründe. Diese Seite hält fest, wo die Website davon abweicht, was der Betreiber schon entschieden hat
und was noch offen ist. **Umgebaut wird erst nach Freigabe**, je Bereich ein eigener PR.

Stand: `main` vom 22.12.2026, aus dem Code gezählt (ohne Tests). „Treffer/Dateien“.

## Entscheidungen

Jede Entscheidung ist mit ihrem Kommentar im Issue verlinkt.

| Datum | Frage | Entscheidung |
| --- | --- | --- |
| [07.12.2026](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/issues/2784#issuecomment-7490469758) | Gold ganz raus oder nur aus Markenflächen? | **Nur aus Logo- und Werbeflächen.** Für Verein und Mitglied bleibt Gold (betrifft #1318 und #1319). |
| [07.12.2026](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/issues/2784#issuecomment-7490469758) | Schrift auch in der App? | **Nein.** Die App behält die Schrift des Handys, bekommt aber den dunklen Grund. |
| [17.12.2026](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/issues/2784#issuecomment-7820230447) | Grund #16191D auf der Website? | **Variante A: bleibt wie heute** (#0A0A0A, Karten #121214). Anthrazit wird nicht umgesetzt. |
| offen | Schrift Asap auf der Website | „separat“ – noch keine Freigabe. |
| offen | Türkis nur als Akzent | „separat“ – noch keine Freigabe. |

## Schrift

| Bereich | Heute | Fundstellen | Markenlinie |
| --- | --- | --- | --- |
| Web (öffentlich, Mitglieder) | Bühne Unbounded 700/800, Text Outfit 400–800, Zahlen Rajdhani 600/700 | `styles/system.css` (`--tls-font-stage`, `--tls-font-text`, `--tls-font-num`), `index.css` (Grundschrift, `.font-heading`), `fonts.css`, `index.html` (Vorabladen). Unbounded 21/9, Outfit 24/8, Rajdhani 33/11, `font-heading` 42/19 | Asap 600–700 / 400–500, Rajdhani nur Zahlen |
| Verwaltung | wie Web, nur über die Rollen | Rajdhani 3/1 | wie Web |
| TV (`pages/display`) | Unbounded über `font-heading` 14/5; `lib/tvType.js` misst Zeilenlängen an Outfit 600 | | Zeilenmaß nach dem Wechsel neu messen |
| Druckansicht im Browser | Unbounded für Titel (`.tls-print-title`), Outfit für Text | `pages/print`, `styles/printView.css` | Asap |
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
| TV (`pages/display`) | überwiegend Schwarz #000 | `components/tv/tv.css`, `bg-black` 5/1, `surface-0/1` je 1 |
| Druck-PDFs | schon Anthrazit („Tirol Luxe“) | `print_layouts.py` |
| Mails | hell: Grund #f4f6f8, Karte #ffffff; Knopf als volle Fläche in #23AAE1 | `backend/email_service.py` (Vorlage mit `cta`) |

Entschieden: bleibt (Variante A). Kein Umbau nötig, auch nicht im TV und in den hellen Mails. Die vielen direkten #0A0A0A-Stellen bleiben Altlast für die
Flächen-Regel aus dem [Design-System](design-system.md).

## Gold

| Bereich | Heute | Bedeutung | Nach der Entscheidung vom 07.12. |
| --- | --- | --- | --- |
| Logo (`Logo.jsx`, `LogoSurfaces.jsx`, `LionArt.jsx`, `BrandingHead.jsx`) | kein Gold | – | erfüllt |
| Löwe auf dem Mitgliedsausweis (`.tls-member-card__logo`) | gold gefärbt | Mitglied | offen (siehe unten) |
| Druck: Flyer, Plakat, Aufsteller (`print_layouts.py`, `print_kit.py`) | kein Gold | – | erfüllt |
| Discord-Stil (`discord_style.py`) | Gold für Sieg, Ergebnis, Preis | Ehre | bleibt |
| Web: Rolle `honor` | 521/114, dazu #FFD700 direkt 79/23 | Platz 1, Pokal, Mitgliedschaft (#1305) | bleibt |
| Verwaltung: Rolle `honor` | 180/40 | wie Web | bleibt |
| App | `honor` 112/45, #FFD700 34/23 | wie Web | bleibt |
| Teilen-Bilder, Liga-Banner (`share_image.py`, `league_rank_banner.py`) | Gold nur für Platz 1 | Ehre | bleibt |
| PDF-Urkunden (`pdf_style.py`, `GOLD_HEX`) | Gold für Platz 1 und Rang-Rahmen | Ehre | bleibt |

**Offen, braucht ein Ja vom Betreiber:** Karten mit `tls-card--gold` gibt es an sechs Stellen in vier Dateien. Die
Klasse färbt **nur beim Zeigen mit der Maus oder beim Fokus** Rand, Schein und Titel golden (`index.css`, `.tls-card`);
ohne Hover bleibt die Kante grau.

| Datei | Wo | Bedeutung heute |
| --- | --- | --- |
| `pages/public/SponsorsPage.jsx` (3×) | Paket-Karten, Liste und die drei Kacheln „Event-Sichtbarkeit“, „Partner-Netzwerk“, „Sponsor werden“ (`SupportLink`) | Werbung. Die goldene Hover-Kante hängt an **jeder** Paket-Karte, auch Hauptsponsor, Platin, Silber und Bronze – sie hat nichts mit dem Paket zu tun |
| `pages/public/PartnersPage.jsx` | Partnerseite, Verweis auf die Sponsoren | Werbung |
| `pages/public/HomePage.jsx` | Startseite, „Ansprechpartner“ | steht für den Verein |
| `pages/public/EventsPage.jsx` | Event-Übersicht, **jede Karte außer Fast Lap** | keine eigene Bedeutung |

Getrennt davon trägt nur das Paket „Gold“ seinen Namen in Gold: Stern und Überschrift (`tierColor.gold`) und der
feine Rand im Ruhezustand (`tierCard.gold`, `border-honor/15`). Das ist der Paketname, wie Silber und Bronze ihre
Farbe tragen.

Dazu der Mitgliedsausweis: `.tls-member-card__logo` (`index.css`, `MemberCardArt.jsx`) färbt den weißen Löwen per
Filter golden (#FFD700). Das ist der Löwe selbst, also eine Logo-Fläche.

Vorschlag: Ob Sponsoren- und Partnerseite als „Werbefläche“ gelten, entscheidet der Betreiber. Wenn ja, bekommen
**alle** Karten dort die türkise Hover-Kante wie jede andere Karte (`tls-card--gold` weg); der Paketname „Gold“
behält seinen Ton. Die Event-Karten tragen Gold ohne Bedeutung und verstoßen gegen „Jede Farbe hat eine Aufgabe“
(#1305): Vorschlag neutrale Kante. Der Löwe auf dem Ausweis wird weiß wie im Logo; Gold kann als Rahmen des
Ausweises bleiben (Mitglied).

## Löwe und Logo

Markenlinie: offizieller Löwe in Weiß, **immer vollständig, nie angeschnitten**; als Logo das **Quer-Logo** (Löwe
weiß, Wortmarke türkis).

| Stelle | Heute | Markenlinie |
| --- | --- | --- |
| Kopfzeile, Fußzeile (`Logo.jsx`, `TLS_WORDMARK`) | Quer-Logo `tls-wordmark.png`: weißer Löwe, Wortmarke #23AAE1 | erfüllt. Im Admin austauschbar (`logo_url`) – dort muss das offizielle Logo liegen |
| Kopfzeile 1024–1439 px, TV-Kopf (`TvParts.jsx`), Startseite (`MascotBadge`) | Löwe allein, vollständig | erfüllt |
| Leere Seiten, Fehler (`LionArt.jsx`) | nachgezeichneter Löwe, vollständig; Zeichen daneben stellen ihn frei (Maske) | erfüllt – ist Bildsprache, kein Logo |
| Team-Seite ohne Banner (`team/TeamHeader.jsx`) | Löwe als Wasserzeichen, 190 % hoch, rechts über den Rand: **angeschnitten** | verstößt |
| Vorstand-Porträt ohne Foto (`.tls-portrait--club::before`, `BoardPortrait.jsx`) | Wasserzeichen rechts/oben über den Rand, rund noch stärker: **angeschnitten** | verstößt |
| Mitgliedsausweis (`.tls-member-card::before`) | Wasserzeichen rechts oben über den Rand: **angeschnitten** | verstößt |
| Mitgliedsausweis (`.tls-member-card__logo`) | Löwe vollständig, aber **gold** | verstößt (siehe Gold) |

Vorschlag: Die drei Wasserzeichen so verkleinern, dass der Löwe ganz im Feld bleibt (gleiche Deckkraft), oder sie
weglassen. Das ist klein und kann in den ersten Umbau-PR.

## Türkis nur als Akzent

Die Vereinsfarbe #23AAE1 steht seit #2729 überall richtig. Große Türkisflächen gibt es nur bei den Hauptknöpfen
(`tls-btn--primary`, App `buttons.primary`) und beim Knopf in den Mails (`email_service.py`, volle Fläche
#23AAE1). Ob die Knöpfe bleiben dürfen, ist Teil der offenen Freigabe.

## Vorher/Nachher-Bilder

Aufgenommen am PC (1440 × 900) mit dem gebauten Stand und erfundenen Testdaten wie im [Bildvergleich](bildvergleich.md)
(Uhr 17.06.2026, API nachgestellt, keine echten Mitglieder). Der Vorschlag ist nur eingespieltes CSS, im Code ist
nichts umgestellt. Asap kommt dafür aus den beiden Druckdateien (400 und 700), die Web-Datei fehlt noch.

| Frage | Heute | Vorschlag |
| --- | --- | --- |
| Asap statt Unbounded und Outfit (Startseite) | ![Startseite heute](../assets/markenlinie/start-heute.png) | ![Startseite mit Asap](../assets/markenlinie/schrift-asap.png) |
| Hauptknopf als türkise Kontur statt Fläche (oben rechts „Mitglied werden“) | ![Startseite heute](../assets/markenlinie/start-heute.png) | ![Hauptknopf als Kontur](../assets/markenlinie/knoepfe-kontur.png) |
| Sponsorenseite: Hover auf einer Silber-Karte | ![Silber-Karte mit goldener Kante](../assets/markenlinie/sponsoren-heute.png) | ![Silber-Karte mit türkiser Kante](../assets/markenlinie/sponsoren-tuerkis.png) |
| Event-Übersicht: Hover auf einer Karte | ![Event-Karte mit goldener Kante](../assets/markenlinie/events-heute.png) | ![Event-Karte mit neutraler Kante](../assets/markenlinie/events-neutral.png) |
| Vorstand ohne Foto: Löwen-Wasserzeichen | ![Löwe angeschnitten](../assets/markenlinie/vorstand-heute.png) | ![Löwe vollständig im Feld](../assets/markenlinie/vorstand-loewe-ganz.png) |

Nicht im Bild: Team-Seite ohne Banner und Mitgliedsausweis (brauchen Anmeldung bzw. Team-Testdaten), TV-Folien. Die
kommen mit dem jeweiligen Umbau-PR aus dem Bildvergleich.

Für den Kommentar im Issue: je Frage die Zeile oben, darunter „Ja / Nein / anders: …“ zum Ankreuzen.

## Nächste Schritte

1. Bilder wie oben als Kommentar ins Issue (vorbereitet, gepostet wird erst nach Freigabe).
2. Betreiber gibt Schrift Asap und Türkis-Akzent auf der Website frei (oder nicht) und sagt, ob Sponsoren- und
   Partnerseite als Werbefläche gelten, was mit den Event-Karten und dem Ausweis-Löwen passiert.
3. Danach je Bereich ein PR mit Vorher/Nachher aus dem Bildvergleich, Release-Zeile und Handbuch:
   Schrift Web und Verwaltung (mit den Löwen-Wasserzeichen), dann TV, dann Teilen-Bilder.

Das Issue bleibt offen, bis umgestellt ist.
