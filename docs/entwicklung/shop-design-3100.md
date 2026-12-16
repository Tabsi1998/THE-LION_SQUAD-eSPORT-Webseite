# Shop-Design: Entwurf (#3100)

Entwurf für den neuen Vereinsshop. Fabian fand den Shop zu billig: kein Bild in der Übersicht, kein Warenkorb im Kopf,
Warenkorb nicht bearbeitbar, nur Vorderseite. Das hier ist **nur der Entwurf** (Bilder + eine statische HTML-Datei).
Die Technik baut die Shop-Umbau-Aufgabe parallel.

Quelle: [`docs/assets/shop-design/entwurf.html`](../assets/shop-design/entwurf.html), im Browser direkt aus dem
Repo zu öffnen (`?s=d-product`, `?s=m-cart` …; `&clean=1` blendet die gelben Anmerkungen aus). Farben, Schriften
und Logo kommen aus dem Repo (`styles/system.css`, `public/fonts`, `public/assets/brand`). Die Produktbilder sind
gezeichnete Platzhalter. Im Shop stehen dort die Mockups aus #1710.

## Ansichten

| Ansicht | Desktop (1440 px) | Handy (390 px) |
| --- | --- | --- |
| Übersicht | ![Übersicht Desktop](../assets/shop-design/d-overview.png) | ![Übersicht Handy](../assets/shop-design/m-overview.png) |
| Übersicht, Maus auf Karte | ![Hover Desktop](../assets/shop-design/d-hover.png) | – |
| Produktseite | ![Produkt Desktop](../assets/shop-design/d-product.png) | ![Produkt Handy](../assets/shop-design/m-product.png) |
| Warenkorb-Seitenleiste | ![Warenkorb Desktop](../assets/shop-design/d-cart.png) | ![Warenkorb Handy](../assets/shop-design/m-cart.png) |
| Kasse | ![Kasse Desktop](../assets/shop-design/d-checkout.png) | ![Kasse Handy](../assets/shop-design/m-checkout.png) |

## Regeln für den Umbau

**Übersicht**
- Raster: 4 Spalten ab 1280 px, 3 ab 1024, 2 am Handy. Abstand 24 px (Handy 12 px), Zeilen 32 px.
- Produktbild 4 : 5, heller Studio-Grund (`#EDEDF0` → `#D6D6DC`, radial). Dunkle Shirts wirken so wie Shop-Fotos.
  Keine Rahmen um die Karte (Regel „Kasten im Kasten“), nur das Bild hat Fläche.
- Maus auf Karte: zweites Bild (Rückseite) statt Vorderseite, feiner Cyan-Rand, unten „Schnellansicht“.
  Am Handy kein Hover, dort zeigt die Galerie auf der Produktseite die Rückseite.
- Abzeichen oben links, höchstens zwei: `Neu` Cyan (brand), `Nur Mitglieder` Gold (honor), `Mit Gamertag` /
  `Name + Nummer` Schwarz, `Nur noch wenige` Orange (warn). Dunkle Schrift auf Farbe (4,5 : 1).
- Unter dem Bild: Art (klein, Versalien), Titel (Outfit 700, 18 px / Handy 15 px), Preis „ab 29,90 €“ in Rajdhani,
  darunter „Mitglieder 24,90 €“ in Gold, rechts die Farbpunkte (höchstens 4, Handy 3, sonst „+n“).
- Filter-Chips (Alle, Shirts, Trikots, Hoodies, Accessoires, Nur Mitglieder) als wischbare Leiste (`tls-swipe`),
  Sortieren rechts.

**Titel und Texte**
- Kein Umbruch mitten im Wort: `overflow-wrap: normal; hyphens: manual; text-wrap: balance`. Lange Namen bekommen
  eine weiche Trennstelle (`&shy;`) im Produktnamen, z. B. „Vereinsmitglieder&shy;shirt“.
- Tippfehler im Produktnamen korrigieren: **Vereinsmitgliedershirt**.
- Varianten immer auf Deutsch: „Schwarz / M“, nie „Black / M“ (Übersetzung der Printful-Farbnamen).

**Produktseite**
- Desktop: Vorschaubilder links (96 px), großes Bild Mitte, Kaufbereich rechts (520 px).
  Handy: Bild in voller Breite zum Wischen (Punkte unten), Vorschaubilder darunter, Kauf-Leiste unten fest.
- Galerie: Vorne, Hinten, Detail (Ausschnitt Druck), andere Farbe/Modell. Pfeile, Zoom. Farbwechsel tauscht
  **alle** Bilder sofort (Bilder je Farbe vorab laden).
- Gamertag-Vorschau: Text liegt clientseitig sofort auf dem Grundbild (Schrift wie Druck), Schild „Vorschau mit
  deinem Gamertag“. Das echte Druckbild rechnet im Hintergrund und ersetzt die Vorschau ohne Sprung.
- Farben als runde Felder 44 px, Name daneben („Farbe: Schwarz“). Größen als Kacheln, ausverkauft gestrichelt und
  durchgestrichen, nicht versteckt. Größentabelle als Link und als aufklappbarer Abschnitt.
- Preis groß (Rajdhani 38 px), bei Mitgliedern der Normalpreis durchgestrichen + Schild „Mitgliederpreis“.
- Drei Hinweise unter dem Knopf: für dich gedruckt, Versand, personalisiert = kein Umtausch.

**Warenkorb**
- Symbol oben rechts im Kopf mit Zähler (Cyan, dunkle Ziffer, Rajdhani). Zähler = Stückzahl.
- Seitenleiste von rechts, 460 px (Handy volle Breite), Seite dahinter abgedunkelt. Öffnet nach „In den Warenkorb“
  (plus kurze Meldung) und beim Klick aufs Symbol. Esc und Klick daneben schließen, Fokus bleibt in der Leiste.
- Je Position: Bild, Name, „Farbe / Größe · Gamertag“, Größe als Auswahl, Menge mit − / +, „Entfernen“ (Rot nur bei
  Hover/Fokus, Rolle `live` für Löschen). Am Handy nur das Mülleimer-Symbol mit `aria-label`.
- Unten fest: Zwischensumme, Versand, Gesamt, „Zur Kasse“, „Weiter einkaufen“.

**Kasse**
- Eigener ruhiger Kopf (nur Logo + „Sichere Kasse“), drei Schritte: Warenkorb ✓ → Anschrift & Versand → Bestätigung.
- Links: Rechnungsanschrift aus dem Vereinsprofil (Ändern), Lieferanschrift als Auswahl, Versand, Zustimmungen.
  Rechts: Bestellung mit Bild und Menge am Bild, Summen inkl. MwSt., Knopf „Zahlungspflichtig bestellen“.
  Am Handy Zusammenfassung oben zuklappbar.
- Kein „ENTWURF“ mehr: Verkaufsbedingungen als echter Link (Inhalt kommt von Fabian/Recht, nicht aus dem Design).

## Offen / nicht Teil des Entwurfs
- Echte Produktfotos bzw. Printful-Mockups je Farbe und Ansicht (#1710) – die Zeichnungen sind nur Platzhalter.
- Preise, Versandkosten und Lieferzeiten im Entwurf sind Beispielwerte.
- Gratis-Versand-Schwelle bewusst weggelassen, bis Fabian eine festlegt.
- Bewegung: Seitenleiste 240 ms (`--tls-motion-mid`), Bildwechsel Überblenden 150 ms, „Bewegung reduzieren“ beachten.
