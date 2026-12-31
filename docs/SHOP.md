# Vereinsshop

Stand: Fundament aus #1703 (Datenmodell) und #1704 (Rechte, Protokoll), dazu Stufen, Notschalter und Preise aus
#1706 (Abschnitt „Einstellungen“ unten), Designs/Druckdateien aus #1708 (Abschnitt „Designs und Druckdateien“) und
der Printful-Adapter aus #1705 (Abschnitt „Printful-Adapter“), die Produktverwaltung aus #1707 mit dem Katalogabgleich
aus #1709 (Abschnitt „Produktverwaltung und Katalogabgleich“) und die Druckvorlagen von Printful mit selbst erzeugten
Druckdateien aus #2069 (Abschnitt „Druckvorlagen und Druckdateien“), Allover mit fertiger Datei als Hintergrund aus #2141
(Abschnitt „Allover: Hintergrund mit Ebenen“), der Testentwurf an Printful aus #2062 (Abschnitt
„Testentwurf an Printful“) und der Bruttopreis aus der Kostenschätzung von Printful aus #2135 (Abschnitt
[Bruttopreise](#bruttopreise-2135)), Teil des Epics #1699. Der Shop ist **von außen
unsichtbar**: Es gibt nur eine öffentliche Route - die Druckdateien für Printful hinter einem Zufallsschlüssel; im Admin
steht er unter Finanzen → Shop. Seit #1714 gibt es die Kasse für angemeldete Käufer mit Shop-Zugang (Abschnitt
[Kasse](#kasse-1714)), seit #1712 die Shop-Seiten (Abschnitt [Shop-Seiten](#shop-seiten-1712)). Steuer (#1701)
folgt.

Code: `backend/services/shop_common.py` (Fehler, Anschriften, Protokoll, personenbezogene Felder),
`shop_catalog.py` (Katalog), `shop_designs.py` (Druckdateien, #1708), `shop_motifs.py` (Motive mit Fassung für dunkle
und helle Shirts, #2069; SVG über den gemeinsamen Baustein `svg_safe.py`), `shop_pricing.py` (Bruttopreise aus der Printful-Schätzung, #2135), `shop_orders.py` (Bestellungen, Ereignisse,
Warenkorb), `shop_schema.py` (Indizes, Migration 13), `backend/routes/shop_admin_routes.py` und
`shop_design_routes.py` (Adminbereich), `shop_print_file_routes.py` (Druckdateien für Printful),
`backend/scripts/shop_schema.py` (Werkzeug).

## Datenmodell

**Schreibzugriffe nur über die Services.** Routen und andere Services rufen `shop_catalog` und `shop_orders`, nie
die Sammlungen direkt. Jede Katalogänderung ist eine Adminaktion mit Person und Grund.

| Sammlung | Inhalt | Eindeutig |
| --- | --- | --- |
| `shop_products` | Produkt: Slug, Titel, Beschreibung, Stand (`draft` Entwurf, `reviewed` geprüft, `active` veröffentlicht, `archived`), Sichtbarkeit (`hidden` nur intern, `members` nur Mitglieder, `public` öffentlich mit Konto), Personalisierung (`none`, `gamertag`, `member_number`, `both`; daraus `gamertag_allowed`), Grundpreis (ohne Printful, sonst leer) und eigener Aufschlag in Cent (leer = allgemeiner gilt), Steuerprofil (Referenz), ältere Einzel-Druckdatei (`design_key`), `version`; seit #1707 der Aufbau: Printful-Abzug (`printful`), Technik, Angebot (`offer`: Farben, Größen), Platzierungen (`placements`), Fläche im Grundpreis (`included_placement`), Prüfung (`review`), `published_at`, `archived_at` und der Stand des Abgleichs (`catalog_sync`); seit #2141 „Untergrund gilt als“ (`print_surface`: `garment`, `light`, `dark`); seit #1712 die Größentabelle (`size_chart`: Maße, Zeilen je Größe in cm, Hinweis) | `slug` |
| `shop_product_versions` | Frühere Fassungen des Produktaufbaus (#1707, „Version vergleichen“): je Änderung der Stand davor - `setup` (Stand, Technik, Angebot, Flächen mit Ebenen, Fläche im Grundpreis, Untergrund, Printful-Produkt), `prices` (Preise der angebotenen Varianten), `cause` (`setup`, `offer`, `layout`, `prices`, `status`), `replaced_at`, `replaced_by` (nur die Kennung); höchstens 30 je Produkt (`shop_catalog.MAX_VERSIONS`) | Index `product_id` + `replaced_at` |
| `shop_variants` | Variante eines Produkts: SKU, Bezeichnung, Größe, Farbe (mit `color_code`), Preis (bei Printful-Produkten der übernommene Selbstkostenpreis), aktiv (= angeboten), Sperre aus dem Abgleich (`blocked_reason`, `blocked_at`), `version` | `sku` |
| `shop_designs` | Druckdatei des Vereins je Fassung: `design_key`, `version` (zählt hoch), `file_ref`, `sha256`, Druckposition; seit #1708 dazu `public_id` (Zufallsschlüssel der öffentlichen Adresse), Pixel, DPI und Druckmaße in Zoll, mit denen sie geprüft wurde, Transparenz, Ausgangsformat und `public_disabled_at` (Aufbewahrung); seit #2069 die Fassung (`variant`: `dark` für dunkle, `light` für helle Shirts), Herkunft (`origin`: `upload` oder `auto_light`), bei SVG das bereinigte SVG (`svg_ref`, nie öffentlich), erkannte Farben (`colors`) und `view_box`, bei einer umgefärbten Fassung `derived_from` und `recolor`. Alte Fassungen bleiben | `design_key` + `version`; `public_id` |
| `shop_design_profiles` | Design bzw. Motiv (#1708, #2069): Titel, Platzierung, feste **Shirtfarben** (`garment_colors`, freiwillig), Notiz, `version`; seit #2069 `light_mode` (`auto` oder `file`), `light_auto` (Stand der automatischen Fassung) und Ausnahmen je Shirtfarbe (`color_variants`) | `design_key` |
| `shop_gamertag_files` | Gamertag-Druckdatei (#1711): Herkunft `gamertag`, Zweck (`test`, `order`), `sha256`, `file_ref`, `public_id`, Maße, Anker, Farbe, `rules_hash`; bei Bestelldateien Konto, Bestellung und Position (personenbezogen: das PNG zeigt den Namen) - nie der Name als Text. Seit #2150 auch die Vereinsnummer einer Bestellung (`kind = "number"`, nur Zweck `order`) | `purpose` + `sha256` (nur Testdateien); `public_id` |
| `shop_print_templates` | Druckvorlage je Printful-Produkt (#2069): Maße je Fläche, Technik und Gruppe (`entries`), Vorlagenbilder (`previews`), `hash` der Maße, `changes` mit `changed_at`, `checked_at`, `last_error`, übersprungene Zeilen mit Grund (`skipped`, #2091) | `printful_product_id` |
| `shop_print_files` | Druckdatei je Produkt, Fläche, Farbe und Gruppe (#2069): Herkunft (`composed`, `upload`), Zweck (`base` mit `version`, `order` je Bestellposition), `sha256`, `file_ref`, `public_id`, Maße, `layout_hash`, `template_hash`, Quellen (seit #2141 bei „Hintergrund plus Ebenen“ zuerst der Hintergrund mit Kennung und Prüfsumme); bei Bestelldateien Konto, Bestellung und Position (personenbezogen) | `public_id`; Produkt + Fläche + Gruppe + Farbe + Version (nur `base`) |
| `shop_printful_catalog` | Zwischenstand des Printful-Katalogs für die Produktsuche (#2069): Produkte, Kategorien, `fetched_at` - keine Person | `id` |
| `shop_design_colors` | Belegung einer Shirtfarbe je Platzierung durch ein Design (#1708): `placement`, `color_key` (kleingeschrieben), `color`, `design_key` - macht „eine Farbe, ein Design“ atomar | `placement` + `color_key` |
| `shop_printful_variants` | Zuordnung Variante → Printful-Variante und -Produkt (Anbieter `printful`); seit #1709 Technik, Einkauf (`base_cost_cents`), Aufpreis je Druckfläche (`placement_costs`), Lager (`availability`, `in_stock`), `synced_at` und eine offene Preiswarnung (`price_warning`); seit #2135 die Bruttoschätzung je Variante (`gross_estimate`: Ware netto, Steuer, brutto, Versandbeispiel AT, Katalog netto beim Schätzen, Zeitpunkt) | `provider` + `variant_id` |
| `shop_carts` | Warenkorb je Konto: Variante, Menge, Gamertag – keine Preise | `user_id` |
| `shop_orders` | Bestellung mit allem Eingefrorenen (unten), Stand (`placed`, seit #2135 `price_changed` „Preis geändert“), Rechnungs- und Lieferanschrift, `printful_external_id`; seit #2135 die letzte Preisprüfung vor dem Auslösen (`price_check`) | `idempotency_key`, `printful_external_id` |
| `shop_order_items` | Position einer Bestellung, eingefroren; seit #2135 ihr Anteil an der Printful-Schätzung (`gross`: netto, Steuer, brutto) | `order_id` + `position` |
| `shop_order_events` | Verlauf einer Bestellung, **nur angehängt** | `order_id` + `event_key` |
| `shop_printful_drafts` | Claim vor dem Anlegen eines Printful-Entwurfs (#1705): `external_id`, Stand (`sending`, `created`, `failed`, `deleting`), Printful-Nummer – keine Person | `external_id` |
| `shop_printful_confirmations` | Claim vor dem Bestätigen bei Printful (#1705): Idempotenzschlüssel, Auftragsnummer, Stand (`sending`, `confirmed`, `unclear`) – keine Person | `order_id`, `idempotency_key` |
| `shop_test_drafts` | Testentwurf an Printful (#2062), eigene Art `test_draft` - keine Bestellung: Stand (`preview`, `sending`, `unclear`, `sent`, `deleting`, `deleted`), Produkt und Variante, Druckdateien mit Prüfsumme und Adresse, Vereinsadresse, gesendeter Rumpf (`payload`), Kostenschätzung, Antwort von Printful, Abweichungen, letzter Fehler - nie ein Gamertag als Text | `id`, `external_id` |

Sichere Vorgaben: Ein neues Produkt ist `draft` und `hidden`, ohne Steuerprofil. Beträge sind ganze Cent, nie
negativ, mit Obergrenzen (Preis 1000 €, Aufschlag 100 €, Versand 100 €, Menge 20 je Position, 20 Positionen).
Unbekannte Felder lehnen Service und Route ab.

### Was eine Bestellung einfriert

`place_order` liest den Katalog genau einmal und schreibt alles in die Bestellung. Eine spätere Änderung an Produkt,
Variante, Druckdatei, Printful-Zuordnung, Profil oder Dolibarr wirkt nie zurück.

- `frozen`: Währung, Summe der Artikel, Vereinsaufschlag (nur bei öffentlichem Kauf, `buyer_kind = public`),
  Versand, Zusatzkosten (`fees_cents`), Gesamtbetrag, Herkunft des Preises (`price_source`: `printful_estimate` oder
  `fallback`, #2135), bei einer Schätzung die Teile von Printful (`printful_costs`: Ware netto, Versand netto,
  Zusatzkosten, Steuer, Gesamt, Zeitpunkt, Land) und die Steuer je Teil (`tax_shares`), **Steuerprofil** (nur die
  Referenz; mischen Positionen verschiedene, bleibt es `None`),
  Art des Kaufs, Zahlungsregeln der Bestellung (`payment_rules`, Felder für #1706: Dolibarr-Zahlungsbedingung,
  Erinnerungstage, Überfälligkeit, Stornoverfahren – ohne Vorgabe, ohne automatisches Storno).
- je Position: Produkt- und Variantenname, SKU, Menge, Einzelpreis, Aufschlag, Zeilensumme (bei einer Schätzung
  maßgeblich; der Einzelpreis ist dann gerundet), Anteil an der Schätzung (`gross`, #2135), **Gamertag** (nur
  Mitglieder bei Produkten mit Gamertag), **Druckdatei-Fassung** mit Prüfsumme, **Printful-Nummern**, Steuerprofil.
  Seit #2069 je Druckfläche genau eine Druckdatei (`print_files`: Grunddatei oder eigene mit Gamertag, Abschnitt „Druckvorlagen und Druckdateien“), dazu die Motiv-Fassungen (`designs`). Bis #2069 je Platzierung (`designs`): Platzierung, Art, Printful-Druckfläche, Technik, Position in Zoll und die
  Fassung des Designs für die Farbe der Variante (`design_key`, `version`, `sha256`) - **alle** Platzierungen, nicht
  nur eine. Gamertag- und Vereinsnummer-Felder stehen als Platzhalter darin (Datei je Bestellung, #1711); ein Produkt
  mit Gamertag-Feld verlangt einen Gamertag. Druckt ein Produkt die Vereinsnummer (#2150), dazu `print_number` (die
  Wunschnummer, vom Server gelesen) und `number_consent` (`given_at`, `version`, `text` der Einwilligung) - sonst
  beide `null`. Seit #1719 dazu `print_areas`: die Druckflächen des Produkts beim Bestellen (für die Vorab-Prüfung).
  `design` bleibt als Kurzform (erstes Design). Gesperrte Varianten und
  Varianten ohne übernommenen Preis sind nicht bestellbar.
- `billing_address`: bestätigte Rechnungsanschrift (Name, Firma, Straße, PLZ, Ort, Land, optional die Nummer des
  Dolibarr-Geschäftspartners) mit `source` (`dolibarr`, `account`, `checkout`) und `confirmed_at`.
- `shipping_address`: Lieferanschrift mit Empfänger, **getrennt** von der Rechnungsanschrift, mit `source` und
  `captured_at`. Nur sie geht später an Printful (#1714, #1718).
- `printful_external_id = lsw-<Bestellung>`: darüber erkennt Printful einen wiederholten Auftrag (#1705).

**Steuer** (#2135): Der Shop rechnet keine eigene Steuer - er übernimmt den Bruttobetrag von Printful (Ware, Versand
und Steuer für das Lieferland) und friert die Teile ein. Ob der Verein selbst Umsatzsteuer ausweist, klärt #1701; bis
dahin zeigt die Rechnung Bruttobeträge ohne eigenen Steuerausweis (Abschnitt [Bruttopreise](#bruttopreise-2135)). Das
Steuerprofil bleibt ein eingefrorenes Feld.

### Idempotenz

- Der Aufrufer gibt je Bestellversuch einen Schlüssel mit. Gespeichert wird `<konto>:<schlüssel>` – ein Schlüssel
  gilt nur für sein Konto. Derselbe Aufruf noch einmal liefert dieselbe Bestellung (`created = False`), ohne zweite
  Positionen und ohne zweites Ereignis. Derselbe Schlüssel mit anderem Inhalt ist ein Konflikt (`ShopConflict`).
- Zwei gleichzeitige Aufrufe: Der eindeutige Index entscheidet. Positionen werden vor der Bestellung geschrieben; wer
  das Rennen verliert, entfernt seine eigenen Positionen und liefert die Bestellung des Gewinners.
- Ereignisse mit festem `event_key` (etwa `placed`, später `payment.full`, `printful.confirmed`) gibt es je Bestellung
  höchstens einmal; wiederholbare Ereignisse bekommen einen neuen Schlüssel.
- Die Schätzung von Printful (#2135) gehört **nicht** zum Schlüssel: derselbe Aufruf noch einmal liefert die erste
  Bestellung, ohne Printful zu fragen - auch ohne Anbieter. Bestellungen von vor #2135 behalten ihre Beträge.

### Ereignisse

`append_event` ist der einzige Schreibweg; es gibt keine Funktion zum Ändern oder Löschen. Ein Ereignis trägt Art,
Zeitpunkt, wer es ausgelöst hat und Daten – **nie eine Anschrift** (der Service lehnt Adressfelder ab, auch
verschachtelt). Die Statusmaschine (#1716) baut darauf auf.

### Bestellstatus (#1716)

Stände und erlaubte Übergänge stehen an genau einer Stelle: `backend/services/shop_order_status.py`. Die Ereignisse
schreibt das Blatt-Modul `shop_order_events.py` (von `shop_orders` weitergereicht) – so gibt es keinen Import-Kreis. Den Stand ändert
nur `shop_order_status.transition(db, order_id, ziel, actor_id=…, source=…, reason=…, expected_version=…)`; Routen
setzen `status` nie selbst.

| Stand | Bezeichnung | weiter nach |
| --- | --- | --- |
| `placed` | bestellt | wartet auf Zahlung, Preis geändert, storniert, Fehler |
| `awaiting_payment` | wartet auf Zahlung | bezahlt, storniert, abgelaufen, Fehler |
| `paid` | bezahlt | wartet auf Freigabe, Preis geändert, storniert, Fehler |
| `awaiting_release` | wartet auf Freigabe | bei Printful angelegt, Preis geändert, storniert, Fehler |
| `price_changed` | Preis geändert (#2135) | wartet auf Zahlung, wartet auf Freigabe, storniert |
| `printful_draft` | bei Printful angelegt | bestätigt, storniert, Fehler |
| `confirmed` | bestätigt | in Produktion, versendet, storniert, Fehler |
| `in_production` | in Produktion | versendet, Fehler |
| `shipped` | versendet | zugestellt, Retoure, Fehler |
| `delivered` | zugestellt | Retoure |
| `failed` | Fehler | wartet auf Zahlung, wartet auf Freigabe, storniert |
| `returned`, `cancelled`, `expired` | Retoure, storniert, abgelaufen | – (Endzustände) |

- **Zur Produktion nur bezahlt:** „wartet auf Freigabe“ und „bei Printful angelegt“ verlangen `paid_at`, das der
  Übergang nach „bezahlt“ setzt. Kein Umweg über „Fehler“ oder „Preis geändert“ bringt eine unbezahlte Bestellung zu
  Printful; sie geht dann zurück nach „wartet auf Zahlung“.
- **Zahlung getrennt:** Offen, teilweise bezahlt, überfällig und gutgeschrieben sind Stände der Dolibarr-Rechnung
  (#1717), keine Bestellstände. Nach `paid` geht es erst bei vollständiger Zahlung; „überfällig“ storniert nichts.
  Die Rechnung selbst (Auftrag, Zeilen, Zahlungsziel, Storno) beschreibt `docs/ABRECHNUNG.md`, Abschnitt
  „Shop-Bestellungen (#1717)“: freigegeben → `awaiting_payment`, voll bezahlt → `paid` (Quelle `dolibarr`); `cancelled`
  und `expired` schließen den Rechnungsauftrag. Beides erledigt der Rechnungs-Job (`shop_billing.sync_orders`,
  `close_ended`) - die Statusmaschine selbst kennt die Abrechnung nicht (kein Import-Kreis).
  `expired` setzt nur ein vom Betreiber ausdrücklich eingestelltes Storno.
- **Idempotent:** Steht die Bestellung schon im Ziel, ändert ein zweiter Aufruf nichts und schreibt kein Ereignis.
  Mit `tolerate_behind=True` gilt das auch für eine verspätete Meldung, deren Ziel auf dem Hauptweg schon hinter dem
  Stand liegt (für die Webhooks, #1720).
- **Versionsprüfung:** Jeder Übergang erhöht `status_version` (ältere Bestellungen ohne Feld zählen als 0) und schreibt
  nur, wenn Stand und Version noch gelten. Ein veraltetes `expected_version` oder ein verlorenes Wettrennen ist
  `ShopConflict` – von zwei gleichzeitigen Übergängen gewinnt genau einer. Auch „Preis geändert“ aus der Prüfung vor
  dem Auslösen erhöht die Version und schreibt `order.status` (Quelle `system`) – über `shop_order_status.record`.
- **Verlauf:** Jeder Übergang hängt das Ereignis `order.status` an (`from`, `to`, `source`, `reason`, `version`; wer und
  wann trägt das Ereignis), einmalig je Version (`event_key = status:<version>`). Quellen: `system`, `finance`,
  `printful`, `dolibarr`, `buyer`. Finanzen ändert nur mit Grund.
- **Abgeschlossen** (`CLOSED`): Endzustände und „zugestellt“. Die Gamertag-Druckdateien gelten ab „versendet“ als nicht
  mehr gebraucht (`shop_gamertag.CLOSED_ORDER_STATES`).

### Warenkorb (#1713)

`backend/services/shop_cart.py`: ein Warenkorb je Konto (kein Gastwarenkorb) in `shop_carts` mit Variante, Menge,
Gamertag und der Art des Kaufs beim letzten Speichern (`buyer_kind`). Preise, Mitgliederstatus und Personalisierung
bestimmt nur der Server; eine Position mit Preis oder Rolle lehnt er ab.

- **Prüfung bei jeder Änderung** (`save`): jede Position mit derselben Vorprüfung wie Kasse und Bestellung
  (`shop_orders._checked_line`: veröffentlicht, lieferbar, Pflichtoptionen, Mindestpreis, Gamertag nur für Mitglieder
  bei Produkten mit Gamertag) und dazu die **Sichtbarkeit**: Mitglieder legen „öffentlich“ und „nur Mitglieder“ in den
  Warenkorb, Nicht-Mitglieder nur „öffentlich“, „nur intern“ geht nie über den Warenkorb. Scheitert eine Position, bleibt
  der alte Warenkorb. **Vereinsnummer:** Der Warenkorb prüft Berechtigung und vergebene Nummer; den Haken der
  Einwilligung verlangt erst die Kasse (`require_consent=False` im Warenkorb).
- **Preise** (`view`): je Stück wie auf der Produktseite (`shop_pricing.display_price`, Aufschlag nur öffentlich), je
  Zeile und gesamt in ganzen Cent, mit dem Hinweis „zzgl. Versand, genauer Betrag an der Kasse“. Den Betrag mit Versand
  für eine Anschrift rechnet die Kasse (`quote_cart`, #1714), die Bestellung friert ihn ein.
- **Mitgliederstatus:** Die Art des Kaufs kommt aus der Mitgliedschaft (`shop_access`). Weicht sie vom letzten Speichern
  ab, rechnet `view` neu und sagt es (`buyer_kind_changed`, `notices`); ein Gamertag fällt für Nicht-Mitglieder weg.
  Auch `save` sagt es, wenn sich der Status seit dem letzten Speichern geändert hat.
- **Nicht mehr bestellbar** (archiviert, gesperrt, nicht mehr sichtbar): Die Position bleibt mit Grund (`problem`) im
  Warenkorb und zählt nicht zur Summe (`all_orderable = false`).
- **Einstellbar** unter Finanzen → Shop → Preise: höchste Menge je Position (`cart_max_quantity`, 1 bis 20, Vorgabe 20 –
  je Variante über alle Positionen, `shop_orders.check_variant_totals`; gilt auch für Kasse und Bestellung) und Verfall (`cart_expiry_days`, 1 bis 365 Tage ohne Änderung, Vorgabe 30). Ein
  verfallener Warenkorb ist leer (`expired`).
- **Seitenleiste im Kopf (#3100):** Je Position liefert `view` zusätzlich `variant_display` (deutsch, „Schwarz / M“ –
  der gespeicherte `variant_label` bleibt Schlüssel), `product_slug`, `color`, `size`, das Titelbild (`image`, bevorzugt
  in der Farbe der Position) und `size_choices` (Größen derselben Farbe mit `orderable`). Das Web zeigt oben rechts ein
  Warenkorb-Symbol mit Stückzahl (`components/tls/ShopCart.jsx`, im Shop immer, sonst nur mit Inhalt); Menge, Größe und
  Entfernen schicken die ganze Liste an `PUT /api/shop/cart` (`lib/shopCart.js`) – Preise und Summe kommen aus der Antwort.
- **Aussehen nach dem Entwurf (#3100, Entwurf in PR #3101: `docs/entwicklung/shop-design-3100.md`):** Übersicht als
  Raster (Handy 2, ab 1024 px 3, ab 1280 px 4 Spalten), Bild 4:5 auf hellem Studio-Grund, höchstens zwei Abzeichen
  (`Nur Mitglieder`, `Mit Gamertag`/`Name + Nummer`), mit der Maus das zweite Bild (`hover_image`: Rückseite in der Farbe
  des Titelbilds, sonst das nächste Bild). Filter-Chips nur aus den echten Produkten: die Art (`category`) leitet
  `shop_storefront.category` aus Printful-Typ, Printful-Name und Titel ab (Trikots, Hoodies, Shirts, sonst Accessoires);
  dazu „Nur Mitglieder“. „Neu“ und „Nur noch wenige“ gibt es nicht – dafür fehlen verlässliche Daten.
  Die Galerie der Produktseite (`pages/public/ShopProductGallery.jsx`, #3067) steht im Aussehen des Entwurfs: Bild 4:5
  auf Studio-Grund, Vorschaubilder am PC links; die Bilder aller Farben lädt der Browser vorab.
- **Schnellere Vorschau:** `shop_storefront.preview` hält gezeichnete Druckbilder im Speicher des Prozesses
  (höchstens 64, je 5 Minuten; Schlüssel: Produkt mit `version`/`updated_at`, Fläche, Farbe, gedruckte Texte). Der
  Browser merkt sich je Seite bis zu 24 Bilder und fragt für dieselben Eingaben nicht noch einmal. Sein Schlüssel
  enthält `preview_stamp` aus der Produktseite (gekürzte Prüfsumme aus Konto, `version`/`updated_at` und gedruckter
  Vereinsnummer, `shop_storefront.preview_stamp`) – nach Kontowechsel oder Produktänderung ohne Neuladen kommt so kein
  altes Bild.
- **Feinschliff nach der QA:** Am Handy haben die Filter-Chips die ganze Breite (wischbar), Sortieren steht darunter in
  einer eigenen Zeile; am PC rechts daneben. Mit der Maus zeigt die Karte unten „Schnellansicht“ wie im Entwurf.

Seit #1714 prüft die gemeinsame Vorprüfung (`shop_orders._checked_line`) die **Sichtbarkeit selbst**
(`shop_orders.VISIBLE_FOR`) – Warenkorb, Kasse (`quote_cart`) und Bestellung (`place_order`) gleich. Nur ein ausdrücklich
interner Weg (`internal=True`, später Vereinsbestellung #1724 und Gewinn #1726) übergeht sie. Die Routen für Käufer stehen
im Abschnitt [Kasse](#kasse-1714).

### Kasse (#1714)

`backend/services/shop_checkout.py`, Routen in `backend/routes/shop_buyer_routes.py`, Seiten `/shop/kasse` und
`/shop/bestellung/<id>` (`frontend/src/pages/user/ShopCheckoutPage.jsx`, `ShopOrderPage.jsx`, Logik in
`frontend/src/lib/shopCheckout.js`).

- **Positionen nur aus dem eigenen Warenkorb.** Die Anfrage bringt Rechnungs- und Lieferanschrift, den Bestellschlüssel,
  die Fassung der akzeptierten Bedingungen, die bestätigte Vorschau und je Position den Haken für die Vereinsnummer – nie
  Variante, Preis, Art des Kaufs oder Gamertag (die Routen lehnen unbekannte Felder mit 422 ab).
- **Anschriften:** Rechnung und Lieferung getrennt (Quelle `checkout`), Empfänger darf abweichen; Land nur Österreich
  (`shop_checkout.COUNTRIES`), die PLZ hat vier Ziffern (Seite und Server). Vorschlag aus dem Konto oder aus Dolibarr fehlt
  noch (siehe unten).
- **Vorschau:** Trägt eine Position einen Gamertag oder druckt die Vereinsnummer, bestätigt der Käufer den gedruckten
  Text (`preview_confirmed`); die Bestellung hält das in `checkout` fest.
- **Bedingungen (#1702):** `shop_checkout.TERMS` ist ein **Platzhalter** (`draft = true`, Fassung `entwurf-1702`), bis die
  Rechtstexte geprüft sind – dann Fassung, Titel und Adresse dort eintragen. Eine andere Fassung als die aktuelle lehnt
  die Kasse ab; die Bestellung friert die akzeptierte ein (`checkout.terms_version`, `terms_draft`).
- **Gesamtbetrag vor dem Knopf (§ 8 FAGG):** Sobald die Lieferanschrift vollständig ist, rechnet die Seite den Betrag
  samt Versand (`/checkout/quote`) und zeigt ihn unmittelbar über „Zahlungspflichtig bestellen“. Die Bestellung schickt
  ihn mit (`expected_total_cents`); der Server rechnet vor dem Bestellen neu und lehnt bei Abweichung mit 409 ab – die
  Seite rechnet dann neu. Der gezeigte Betrag steht in `checkout.shown_total_cents`.
- **Idempotenz:** Die Seite erzeugt je Bestellversuch einen Schlüssel und legt ihn in den Sitzungsspeicher – Doppelklick
  und Reload schicken denselben; zwei gleichzeitige Klicks entscheidet der eindeutige Index. Nach einem Reload fragt die
  Kasse mit dem Schlüssel nach (`GET /api/shop/checkout?key=…`, `placed_order_id`) und führt zur schon angelegten
  Bestellung. Erst nach der Bestellung gibt es einen neuen Schlüssel.
- **Warenkorb leeren:** Nach jeder erfolgreichen Bestellung ist der Warenkorb leer. Die Bestellung merkt sich einen
  Fingerabdruck ihres Warenkorbs (`checkout.cart_hash`: Variante, Menge, Gamertag). Ein alter Schlüssel liefert die
  Bestellung nur, wenn der Warenkorb leer ist oder genau so aussieht (dann wird er geleert); liegt inzwischen etwas
  anderes darin, antwortet der Server 409 und der neue Warenkorb bleibt.
- **Zahlung per Überweisung** (Entscheidung vom 07.12.2026): Zahlungsziel 14 Tage, Erinnerung nach 10 und 17 Tagen, Storno
  nur von Hand – als `frozen.payment_rules` (`reminder_days`, `overdue_after_days`, `cancel_procedure = manual`). Die
  Zusammenfassung nennt Betrag, Verwendungszweck (`LSW-` plus zehn Zeichen der Bestellung, bis die Rechnung aus Dolibarr
  kommt, #1717), Zahlungsziel als Wiener Kalendertag und – wie der Zahlungs-QR (#1244) – Kontoinhaber, IBAN und BIC
  aus Dolibarr mit Kopier-Zeilen und QR-Code. Die Bankdaten stehen nur in der Antwort, nie in der Datenbank; ohne
  lesbares Konto gibt es den Hinweis auf die Rechnung. Der Versand beginnt erst nach Zahlungseingang.
- **Betrag:** `POST /api/shop/checkout/quote` rechnet mit derselben Prüfung und Grundlage wie die Bestellung
  (`quote_cart`); mit Printful-Schlüssel schätzt Printful, sonst gilt der Rückfall mit der Ersatzpauschale.

| Route (Anmeldung **und** `require_shop_viewer()`) | Zweck |
| --- | --- |
| `GET /api/shop/cart`, `PUT /api/shop/cart` | Eigener Warenkorb (#1713) |
| `GET /api/shop/checkout` | Warenkorb, Positionen mit Vorschau bzw. Vereinsnummer, Bedingungen, Zahlungsart; mit `?key=` die schon angelegte Bestellung |
| `POST /api/shop/checkout/quote` | Betrag mit Versand für die Lieferanschrift – keine Datei |
| `POST /api/shop/checkout/orders` | Bestellen aus dem eigenen Warenkorb |
| `GET /api/shop/orders/mine/{order_id}` | Zusammenfassung der eigenen Bestellung – fremde sind 404 |
| `POST /api/shop/products/{slug}/preview` | Druckbild einer Fläche mit dem eigenen Gamertag (#1712) – PNG, nur Mitglieder (sonst 403), nichts wird abgelegt |

Ohne Konto 401, ohne Shop-Zugang (Stufe) 404. Schreibende Routen sind je Konto gedrosselt (`shop_buyer_routes.LIMITS`)
und nehmen höchstens 16 KB an (`body_limits`). Regel 3 in `scripts/check-code-patterns.py` gibt jede Käufer-Route einzeln
frei (`BUYER_SHOP_ROUTES`) und verlangt beide Wächter – `require_shop_viewer` nur aufgerufen (`Depends(require_shop_viewer())`;
ohne Klammern wäre die Fabrik selbst die Abhängigkeit und prüfte nichts).

**Offen aus #1714:** Anschriften aus Konto bzw. Dolibarr vorschlagen (nur nach Zustimmung), die Vorschau als Bild auch in
der Kasse (auf der Produktseite gibt es sie seit #1712), die Rechnung in Dolibarr (#1717) und die geprüften Bedingungen
(#1702).

### Shop-Seiten (#1712)

`backend/services/shop_storefront.py`, Routen in `backend/routes/shop_catalog_routes.py`, Seiten `/shop` und
`/shop/<slug>` (`frontend/src/pages/public/ShopPage.jsx`, `ShopProductPage.jsx`, Logik in
`frontend/src/lib/shopStorefront.js`).

- **Zugang:** `GET /api/shop/products` und `GET /api/shop/products/<slug>` hängen nur am Shop-Zugang
  (`require_shop_viewer()`, je Stufe) – bei „Öffentlich“ auch für Gäste. Sie stehen einzeln in `CATALOG_SHOP_ROUTES`
  (Regel 3 in `scripts/check-code-patterns.py`), nur lesend und je Adresse gedrosselt.
- **Sichtbarkeit:** dieselbe Regel wie Warenkorb und Bestellung (`shop_orders.VISIBLE_FOR`): Gäste und Konten ohne aktive
  Mitgliedschaft sehen nur „öffentlich“, Mitglieder dazu „nur Mitglieder“; „nur intern“, Entwürfe und Archiviertes nie.
  Ein nicht sichtbares Produkt ist 404 wie ein unbekanntes – der Server liefert es gar nicht aus. Im Test-Betrieb
  („Nur Admins“) sieht ein Admin ohne eigene Mitgliedschaft also nur öffentliche Produkte, wie im Warenkorb.
- **Preis:** je Variante `shop_pricing.display_price` mit der Art des Kaufs aus der Mitgliedschaft – derselbe Preis wie
  im Warenkorb; für Mitglieder als „Mitgliederpreis“ gekennzeichnet (`price_label`). Einkauf, Aufschlag, SKU und
  Printful-Kennungen gehen nicht hinaus.
- **Bestellbar** heißt: aktiv, nicht gesperrt, bei Printful als lieferbar gemeldet, Pflichtoptionen gewählt, Preis nicht
  unter dem Mindestpreis. Nicht bestellbare Varianten stehen ohne Preis als „nicht lieferbar“ da. Gamertag, Vereinsnummer
  und Menge prüft weiter der Warenkorb.
- **Seite:** Farbe und Größe als Radiogruppen (Pfeiltasten), Menge, Gamertag für Mitglieder bei Produkten mit Gamertag,
  Hinweise zu Lieferung, Personalisierung, Widerruf und Konto. „In den Warenkorb“ liest den eigenen Warenkorb und
  schickt ihn mit der neuen Position zurück (`PUT /api/shop/cart`) – nie einen Preis. Gäste sehen „Anmelden zum
  Bestellen“. Beide Seiten setzen `noindex, follow`.
- **Bilder (#1710):** Liste (`image`, das Titelbild) und Produktseite (`images`) liefern nur freigegebene, nicht ersetzte
  Bilder mit `alt`, Farbe, Ansicht, `src` und `srcset` (WebP in 480/960/1600 px, nie größer als das Original). Die
  Adresse `GET /api/shop/products/<slug>/images/<id>/<breite>.webp` hängt am Produkt: wer es nicht sehen darf, bekommt
  404 – Bilder von Mitgliederprodukten also nie für Gäste. Abschnitt [Mockups](#mockups-und-produktbilder-1710).
- **Größentabelle:** Maße in cm je Größe, im Admin gepflegt (Produkte → Schritt „Farben und Größen“ → „Größentabelle“,
  `PATCH /api/admin/shop/products/<id>` mit `size_chart`, Prüfung `shop_catalog.clean_size_chart`: höchstens 6 Maße und
  30 Größen, Werte über 0 bis 400 cm, eine Nachkommastelle, jede Größe und jedes Maß nur einmal). Der Printful-Vertrag
  (Stufe 1, #1728) hat keine Größen-API, deshalb von Hand; mit echtem Konto prüfen, ob die Maße aus dem Katalog kommen
  können. Die Tabelle ändert weder Druck noch Preis: auch veröffentlicht änderbar, ohne zurück auf „Entwurf“. Auf der
  Seite ein aufklappbarer Abschnitt mit echter Tabelle (Kopfzeilen, gewählte Größe markiert).
- **Gamertag-Vorgabe:** Mitglieder bekommen bei Produkten mit Gamertag den Gamertag aus ihrem Vereinsprofil
  (`club_member_profiles` mit `dolibarr_member_id`, vom Dolibarr-Abgleich gepflegt) als `gamertag_default` - nur den
  eigenen, als änderbaren Vorschlag im Feld.
- **Vorschau des Druckbilds:** `preview_areas` nennt die Flächen mit Gamertag bzw. Vereinsnummer (Kennung, Name, welche
  Texte - keine Maße). Je Fläche holt die Seite nach einer kurzen Tipp-Pause `POST /api/shop/products/<slug>/preview`
  (Fläche, Farbe, Gamertag im Rumpf - nie in der Adresse, sonst stünde der Name im Zugriffslog). Der Server prüft den
  Namen wie die Bestellung (`shop_gamertag.clean_text`, Wortfilter) und rendert mit `shop_print_files.preview_png(…,
  texts=…)` genau die Ebenen der Bestelldatei; die Vereinsnummer liest er selbst (`jersey_numbers.print_number`). Passt
  der Name nicht (zu lang, zu breit, Zeichen, Wortfilter), kommt der Grund als 400. Nur Mitglieder (sonst 403), je Konto
  gedrosselt (`LIMITS["preview"]`), nichts wird abgelegt.
- **Bestätigung:** Steht ein eigener Gamertag auf einer Fläche mit Gamertag, bestätigt der Käufer genau dieses Druckbild
  (Haken), bevor „In den Warenkorb“ geht; ein anderer Name oder eine andere Farbe hebt den Haken auf, ein Fehler in der
  Vorschau sperrt ihn. Die Kasse verlangt ihre Bestätigung weiter (`preview_confirmed`).
- **Hauptmenü:** Der Menü-Editor hat den Eintrag „Shop“ (Schlüssel `shop`, vor der FAQ). `GET /api/nav` lässt ihn weg,
  wenn `shop_access.can_view_shop` für die Person nein sagt - der Shop verrät nicht, dass es ihn gibt. Die Website fragt
  das Menü nach An- und Abmelden neu.
- **Galerie** (`frontend/src/pages/public/ShopProductGallery.jsx`, Logik in `frontend/src/lib/shopGallery.js`): die
  freigegebenen Bilder aus `images`. Je Farbe ihre Bilder und die ohne Farbe; hat eine Farbe keine eigenen und es gibt
  keine neutralen, stehen alle mit dem Hinweis „Abbildung in anderer Farbe“. Beim Farbwechsel bleibt die Ansicht
  (hinten bleibt hinten). Vorschaubilder je Ansicht (Pfeiltasten, Pos1/Ende); ein Klick oder Enter öffnet die
  Großansicht (Dialog, Escape schließt, Pfeile blättern), dort zoomt ein zweiter Klick auf den Punkt unter dem Zeiger.
  Alt-Text aus dem Admin, sonst Titel, Farbe und Ansicht. Fester quadratischer Rahmen (kein Springen), Bilder mit
  `sizes`; Bewegung nur über `--tls-motion-*`, mit „Bewegung reduzieren“ ohne Übergang. In der Liste `/shop` das
  Titelbild je Produkt (`image`), die ersten drei sofort, der Rest beim Scrollen.
- **360°/3D:** nicht gebaut, siehe [Mockups](#mockups-und-produktbilder-1710) – die 2D-Galerie hat alle Funktionen.

### Indizes, Migration, Rückweg

Die Indizes stehen in `database.AUDIT_UNIQUE_INDEXES` bzw. `AUDIT_INDEXES`: Jeder Start legt sie an, und die
Prüfung „Eindeutige Indizes“ unter **Betrieb → Checks** meldet einen fehlenden. Dubletten in Shop-Sammlungen
bereinigt `scripts/unique_index_duplicates.py` nie selbst (Regel `MANUAL`): Bestellungen, Positionen und Ereignisse
sind Nachweise, der Katalog ist eine Entscheidung der Finanzen. Nur doppelte Warenkörbe räumt es auf (der älteste bleibt).

Migration 13 `shop_data_model` legt die Shop-Indizes einmal an und steht danach in `schema_migrations`. Migration 14
`shop_motif_variants` (#2069) macht aus Designs Motive - Trockenlauf und Rückweg im Abschnitt
[Motive](#motive-2069).

```bash
docker compose exec backend python scripts/shop_schema.py                       # Trockenlauf: was fehlt, wie viele Zeilen
docker compose exec backend python scripts/shop_schema.py --anwenden            # fehlende Indizes anlegen
docker compose exec backend python scripts/shop_schema.py --abbauen             # Rückweg ansehen
docker compose exec backend python scripts/shop_schema.py --abbauen --anwenden  # Rückweg ausführen
```

Der Rückweg entfernt die Shop-Indizes und trägt Migration 13 aus – nur, solange **keine** Shop-Sammlung Daten hat;
sonst verweigert er (Rückgabe 1) und nennt die Sammlungen. Danach die ältere Version einspielen
(`scripts/rollback-release.sh`); läuft die neue weiter, legt der nächste Start die Indizes wieder an. Sammlungen
selbst entfernt er nicht – leere Sammlungen ohne Index stören nicht.

### Datenschutz und Sicherheit

- Personenbezogene Felder stehen in `shop_common.PERSONAL_FIELDS`: an Bestellungen Konto, Rechnungs- und
  Lieferanschrift; an Positionen Konto, Gamertag und gedruckte Vereinsnummer (#2150); der Warenkorb. Die Einordnung für
  Auskunft und Löschung steht in `services/personal_data.py`:
  - **Auskunft:** `shop_orders` (ohne interne Schlüssel), `shop_order_items` (mit Nummer und Einwilligung),
    `shop_cart`, `shop_gamertag_files` (mit `kind`), `shop_print_files`.
  - **Kontolöschung:** Bestellungen und Positionen behalten Beträge und Verlauf für die Buchhaltung (die Rechnung
    liegt in Dolibarr); Anschriften werden bis auf das Land überschrieben, Gamertag und Vereinsnummer entfernt (der
    Nachweis der Einwilligung bleibt ohne Nummer), der Warenkorb gelöscht. Ereignisse bleiben – sie tragen keine
    Anschrift und nie eine Nummer. Fristen und offene Bestellungen regelt #1731.
- **Keine Bank- und Zugangsdaten im Modell.** Bezahlt wird per Überweisung auf die Dolibarr-Rechnung; Schlüssel für
  Printful gehören in den verschlüsselten Speicher (#1705/#1706). `shop_common.FORBIDDEN_FIELD_PARTS` und
  `test_shop_model_unit` halten jedes Feld daran fest.
- Preise bestimmt nur der Server. Die Bestellung nimmt Variante, Menge, Gamertag und den Haken für die Vereinsnummer
  (`number_consent`) – nie einen Preis und nie eine Nummer.

## Rechte und Protokoll

Bereich **Finanzen** (`finance`) mit Zwei-Faktor, kein eigener Bereich. Club-Admin und Superadmin haben ihn über
die Rolle, andere über eine Freigabe. Matrix: [docs/ROLLEN.md](ROLLEN.md#shop-1704).

| Route | Zweck |
| --- | --- |
| `GET /api/admin/shop/products` | Produkte lesen, mit Übersicht (Stand, Printful, Sperren, Preiswarnungen) |
| `POST /api/admin/shop/products` | Produkt anlegen (nur Titel Pflicht, immer Entwurf; Grund optional) |
| `GET /api/admin/shop/products/{id}` | Produkt mit allem für den Aufbau (#1707, Abschnitt unten) |
| `PATCH /api/admin/shop/products/{id}` | Grunddaten ändern (Grund optional) - nie den Stand |
| `POST /api/admin/shop/products/{id}/variants` | Variante anlegen (Grund optional) |
| `PATCH /api/admin/shop/variants/{id}` | Variante ändern (Grund optional) |
| `GET /api/admin/shop/orders` | Bestellungen lesen – ohne Anschriften und Namen, mit Filtern und Schnellfiltern (#1723) |
| `GET /api/admin/shop/orders/export.csv` | CSV für den Kassier – ohne Anschrift, Namen, Bankdaten, Konto-Kennung (#1723) |
| `GET /api/admin/shop/orders/{id}` | Bestellung mit Positionen, Anschriften, Druckdateien, Rechnung und Verlauf – jeder Abruf im Protokoll |
| `POST /api/admin/shop/orders/{id}/action` | Erneut versuchen, zurück zur Zahlung, stornieren – mit Grund und Version (#1723) |
| `POST /api/admin/shop/orders/{id}/notes` | Notiz in den Verlauf, auf Wunsch Markierung erledigen (#1723) |

`scripts/check-code-patterns.py` (Regel 3) hält fest: Jede Route mit `shop` im Pfad liegt unter `/api/admin/shop`
und hängt an `require_area("finance")`. Öffentlich ist nur, was in `PUBLIC_SHOP_ROUTES` mit Methode, genauem Pfad,
Datei und Begründung steht - bisher allein `GET /api/shop/print-files/{public_id}/{filename}` (#1708; seit #2069
liefert sie auch die erzeugten Druckdateien aus `shop_print_files`). Jede andere
öffentliche Shop-Route schlägt fehl, bis sie dort bewusst freigegeben wird (Shop-Seiten #1712). Käufer-Routen (#1714)
stehen einzeln in `BUYER_SHOP_ROUTES` unter `/api/shop/` und hängen an `get_current_user` und
`shop_access.require_shop_viewer()` ([Kasse](#kasse-1714)).

**Protokoll** (Betrieb → Ereignisse, Quelle Adminaktionen): `shop_common.record_admin_action` schreibt jede Aktion
mit Person (`actor_id`), Ziel und Grund (Pflicht, eine Zeile, Mail-Adressen gekürzt) – nie mit Anschrift. Preis- und
Sichtbarkeitsänderungen stehen als eigene Einträge mit vorher und nachher. Lesen ist keine Adminaktion – außer der
Einzelansicht einer Bestellung, die Anschriften zeigt (`shop.order.view`, #1723); ein Speichern ohne Änderung schreibt
nichts.

| Aktion | Wann |
| --- | --- |
| `shop.product.create`, `shop.product.update` | Produkt angelegt bzw. geändert |
| `shop.product.price` | Preis oder Aufschlag eines Produkts bzw. Preis einer Variante |
| `shop.product.visibility` | Sichtbarkeit |
| `shop.variant.create`, `shop.variant.update` | Variante angelegt bzw. geändert |
| `shop.design.add`, `shop.printful_variant.set` | Druckdatei-Fassung (mit Prüfsumme, Pixeln, DPI - nie mit dem Zufallsschlüssel), Printful-Zuordnung |
| `shop.design.profile` | Design angelegt bzw. Titel, Shirtfarben (vorher/nachher), Ausnahmen je Shirtfarbe (vorher/nachher, #2069) oder Notiz geändert (#1708) |
| `shop.design.light`, `shop.motif.settings` | Fassung für helle Shirts auf eigene Datei bzw. zurück auf automatisch; Ersatzfarbe, Helligkeits-Schwelle oder Schwellen der Paar-Prüfung, vorher/nachher (#2069, #2084) |
| `shop.design.pair` | Motiv als Paar hochgeladen: beide Versionen, Ampel, Zuordnung getauscht ja/nein, Warnungen bestätigt ja/nein (#2084) |
| `shop.design.placement` | Druckbreite, Druckbereich oder Mindest-DPI einer Platzierung, vorher/nachher (#1708) |
| `shop.product.catalog`, `shop.product.offer` | Printful-Produkt gewählt (vorher/nachher), Farben und Größen angeboten (#1707) |
| `shop.product.placements`, `shop.product.designs` | Platzierungen mit Position (vorher/nachher), Design je Platzierung und Farbe (#1707) |
| `shop.product.status` | Stand vorher/nachher mit Prüfergebnis; auch „zurück auf Entwurf“ nach einer Änderung (#1707) |
| `shop.product.layout`, `shop.print_file.add` | Druckflächen geändert bzw. Umstellung (vorher/nachher); Druckdatei erzeugt oder hochgeladen (#2069) |
| `shop.print_template.change`, `shop.print.presets` | Printful hat Maße einer Fläche geändert; Positions-Vorgaben oder Regeln geändert (#2069) |
| `shop.catalog.sync` | Abgleich mit Printful: gesperrte, freigegebene Varianten, Preisänderungen - nur wenn sich etwas ändert (#1709) |
| `shop.gamertag.rules`, `shop.gamertag.file` | Regeln der Gamertag-Druckdatei (vorher/nachher) bzw. Testdatei mit Prüfsumme und Maßen - nie mit dem Namen (#1711) |
| `shop.test_draft.send`, `shop.test_draft.delete`, `shop.test_draft.recheck` | Testentwurf an Printful gesendet, gelöscht bzw. nachgesehen (#2062, #2138 – beim Nachsehen auch der Aufbau der Antwort ohne Werte): `external_id`, Printful-Nummer, Produkt, Variante, Prüfsummen der Dateien, Zahl der Abweichungen - nie Anschrift oder Gamertag |
| `shop.order.view` | Einzelansicht einer Bestellung mit Anschrift geöffnet (#1723) |
| `shop.order.query` | Finanzen löst eine Rückfrage an den Käufer aus – mit Anlass, je Anlass einmal (#1722) |
| `shop.order.status`, `shop.order.cancel` | Finanzen ändert den Stand bzw. storniert aus der Bestellübersicht – mit Grund und Ziel (#1723) |
| `shop.order.export` | CSV der Bestellungen: Auswahl und Zahl der Zeilen (#1723) |
| `shop.order.release`, `shop.order.printful_confirm` | vorgesehen für #1718, #1721 |
| `shop.order.club`, `shop.order.prize` | vorgesehen für #1724, #1726 |
| `shop.config` | Einstellungen geändert (#1706): Stufe, Freigabe „Steuer geklärt“, Notschalter, Preise, Printful-Schlüssel – mit vorher und nachher, nie mit Schlüssel |

**Menü:** Verwaltung → Finanzen → **Shop** (`/admin/shop`, #1706) - ein Menüeintrag mit Reitern: **Einstellungen**
(`/admin/shop`), **Bestellungen** (`/admin/shop/orders`, #1723), **Produkte** (`/admin/shop/products`, #1707), **Motive** (`/admin/shop/designs`, #1708, seit #2069 „Motive“ statt „Designs“), **Gamertag** (`/admin/shop/gamertag`, #1711) und
**Testentwurf** (`/admin/shop/test-draft`, #2062) - Reiter in `frontend/src/pages/admin/ShopTabs.jsx`, ohne das Menü zu
verlängern; auf dem Handy scrollen die Reiter in ihrer Leiste seitlich.

### Bestellübersicht (#1723)

`services/shop_order_admin.py`, Seite `AdminShopOrdersPage.jsx`. Stände ändert nur die Statusmaschine (#1716).

- **Filter:** Stand, Zeitraum (Tag des Anlegens, Wiener Uhr, wie der Export der Finanzen), Art des Kaufs, Produkt,
  Quelle (Käufer, Verein, Gewinn – ohne `order_source` gilt „Käufer“; Verein und Gewinn kommen mit #1724/#1726).
  Die Liste zeigt höchstens 200, die neuesten zuerst.
- **Schnellfilter** (auch auf der Startseite der Verwaltung als Aufgabe „Shop-Bestellungen“, nur für Finanzen):
  *wartet auf Freigabe* (Stand), *Fehler* (Stand „Fehler“ ohne Anhalten), *angehalten* (Markierung von Printful
  `…put_hold…`, #1720), *Prüffall* (Preis geändert, Vorab-Prüfung mit Warnung oder Fehler, sonstige offene Markierung).
- **Aktionen** (immer mit Grund und gelesener Version, sonst 409): aus „Fehler“ und „Preis geändert“ *erneut
  versuchen* (zurück in die Freigabe, nur bezahlt) oder *zurück zur Zahlung* (nur unbezahlt); *stornieren*, solange kein Auftrag bei
  Printful besteht – danach gehört es zu Storno und Retoure (#1721). Die Auslösung bei Printful selbst kommt mit #1718.
  Eine Aktion erledigt die Markierung `attention` (Ereignis `order.attention_resolved`).
- **Einzelansicht:** Positionen mit eingefrorenen Preisen, Gamertag und Nummer, Druckdateien (eigene Datei bzw.
  Grunddatei, abgeschaltete Adressen leer), je Position ein Bild (`mockup`, `shop_order_admin.with_mockups`): mit
  Gamertag genau das Mockup, das der Käufer in der Kasse bestätigt hat (Schlüssel aus Variante, Gamertag und Aufbau;
  Bild über `GET /api/admin/shop/orders/{id}/mockups/{mockup}/{ansicht}/{breite}.webp`, nur Finanzen, nur über die
  eigene Bestellung, `no-store`), sonst die aktuellen Bilder des Produkts in der Farbe der Variante (Stand von heute,
  so beschriftet). Ist das Gamertag-Mockup nach der Aufbewahrung weg, sagt die Ansicht das; maßgeblich bleibt die
  Druckdatei, Vorab-Prüfung, Printful-Nummern, Sendungen, Rechnung mit Zahlungsstand und
  Link nach Dolibarr, Verlauf und Notizen (`order.note`, ohne Namen und Anschrift, Mail-Adressen gekürzt; Notizen
  und Gründe bleiben als Nachweis auch nach einer Kontolöschung).
- **Finanzübersicht (#1399):** Bei einer Shop-Rechnung führt der Name „Vereinsshop“ (offene Aufträge, Rechnungen,
  Einzelansicht) zur Bestellung in der Bestellübersicht (`lib/billing.js` `sourceLink`, über `registration_id`).
- **Noch offen aus #1723:** „Freigeben“ löst bei Printful aus (#1718) und die Abnahme durch die Finanzen
  (drei Testbestellungen) – beides braucht das echte Printful-Konto.
- **CSV:** Bestellnummer, Datum, Stand, Art des Kaufs, Quelle, Positionen, Beträge, Rechnung, Zahlungsstand, bezahlt am
  – keine Anschrift, kein Name, keine Bankdaten, keine Konto-Kennung; Formeln werden entschärft (`csv_safe`).

## Bedrohungsmodell (#1729)

Wogegen der Shop geschützt ist und welcher Test es belegt. `backend/tests/test_shop_security_flow.py` prüft, dass es
jeden hier genannten Test gibt und jede Bedrohung mindestens einen nennt. Befunde stehen hier knapp und ohne Anleitung
(das Repository ist öffentlich); Einzelheiten zu einer Lücke gehören in eine private Sicherheitsmeldung.

| Bedrohung | Schutz | Nachweis |
| --- | --- | --- |
| **Preismanipulation** | Preise, Aufschlag, Versand und Mitgliederstatus bestimmt nur der Server; Warenkorb und Bestellung nehmen nur Variante, Menge, Gamertag und Einwilligung. Die Bestellung friert die Beträge ein. Höchstmenge je Variante über alle Positionen. | `test_shop_cart_unit.py::test_the_browser_can_not_send_a_price_or_a_role`, `test_shop_model_unit.py::test_an_order_freezes_prices_markup_shipping_tax_profile_gamertag_design_and_printful`, `test_shop_cart_unit.py::test_the_quantity_limit_counts_the_same_variant_over_all_lines` |
| **Rollenanhebung** | Verwaltung nur mit Bereich Finanzen und Zwei-Faktor (Regel 3 in `scripts/check-code-patterns.py`). Mitglied oder nicht kommt aus der Mitgliedschaft, nie aus der Anfrage; „nur intern“ nie über Warenkorb, Kasse oder Bestellung (`place_order` prüft selbst, #1714). | `test_shop_checkout_unit.py::test_place_order_checks_visibility_itself`, `test_shop_admin_flow.py::test_player_member_and_tournament_lead_may_nothing_in_the_shop`, `test_shop_admin_flow.py::test_without_the_second_factor_no_one_gets_in`, `test_shop_cart_unit.py::test_visibility_decides_who_may_put_a_product_in_the_cart`, `test_shop_cart_unit.py::test_losing_the_membership_recalculates_and_drops_the_gamertag` |
| **Fremde Bestellungen** | Liste und Einzelansicht aller Bestellungen nur für Finanzen. Bestellschlüssel gelten je Konto. Die Käufer-Routen der Kasse (#1714) brauchen Anmeldung und Shop-Zugang; eine fremde Bestellkennung ist 404. Übersicht, Export, Aktionen und Notizen (#1723) sind ebenfalls nur für Finanzen. | `test_shop_admin_flow.py::test_player_member_and_tournament_lead_may_nothing_in_the_shop`, `test_shop_model_unit.py::test_idempotency_keys_belong_to_one_account`, `test_shop_access_flow.py::test_the_guard_for_later_shop_pages_answers_404_to_everyone_who_may_not_look`, `test_shop_checkout_flow.py::test_a_foreign_order_is_404`, `test_shop_admin_flow.py::test_buyer_shop_routes_need_an_account_and_shop_access`, `test_shop_order_overview_flow.py::test_only_finance_sees_the_overview_and_its_actions` |
| **Gamertag-Missbrauch** | Nur Mitglieder bei Produkten mit Gamertag; 2 bis 24 Zeichen ohne Markup und Steuerzeichen; der Wortfilter der Moderation läuft vor dem Rendern; der Name steht nie im Log oder Protokoll. | `test_shop_security_flow.py::test_a_gamertag_with_markup_control_characters_or_wrong_length_is_refused`, `test_shop_model_unit.py::test_the_gamertag_is_only_for_members_on_products_that_allow_it`, `test_shop_gamertag_flow.py::test_the_word_filter_of_the_moderation_runs_before_rendering`, `test_shop_gamertag_flow.py::test_the_name_never_appears_in_the_log_or_the_audit_trail` |
| **Webhook-Fälschung** | Ohne Geheimnis bleibt die Tür zu (503), ohne gültige Signatur 401, nichts ändert sich. Wiederholungen ändern nichts. Tracking-Links nur `https://`. | `test_shop_printful_webhooks_unit.py::test_the_route_is_closed_without_secret_rejects_bad_signatures_and_applies_good_ones`, `test_shop_printful_webhooks_unit.py::test_unsigned_or_wrongly_signed_messages_change_nothing`, `test_shop_printful_webhooks_unit.py::test_shipment_sent_moves_to_shipped_and_keeps_only_safe_tracking` |
| **Doppelbestellung** | Bestellschlüssel je Konto mit eindeutigem Index: derselbe Auftrag zweimal ergibt eine Bestellung, derselbe Schlüssel mit anderem Inhalt einen Konflikt, ein verlorenes Rennen keine Reste. Eine Webhook-Meldung wirkt nur einmal. | `test_shop_model_unit.py::test_the_same_order_twice_gives_one_order_one_set_of_items_and_one_placed_event`, `test_shop_model_unit.py::test_the_same_key_with_a_different_order_is_a_conflict`, `test_shop_model_unit.py::test_a_lost_race_on_the_key_leaves_no_second_order_and_no_stray_items`, `test_shop_printful_webhooks_unit.py::test_the_same_message_twice_changes_nothing_the_second_time` |
| **Abfluss von Adressen** | Anschriften nur in der Einzelansicht für Finanzen; nicht in der Liste, nicht in Ereignissen, nicht im Protokoll, nicht in Webhook-Antworten. Die Kontolöschung überschreibt sie bis auf das Land. Der CSV-Export hat weder Anschrift, Namen noch Konto-Kennung und steht im Protokoll; Mail-Adressen in Notizen werden gekürzt. | `test_shop_admin_flow.py::test_the_order_list_shows_no_addresses_and_the_detail_its_events`, `test_shop_admin_flow.py::test_no_log_entry_of_the_shop_carries_an_address`, `test_shop_model_unit.py::test_events_carry_no_addresses`, `test_shop_model_unit.py::test_erasing_an_account_overwrites_addresses_and_gamertag_and_drops_the_cart`, `test_shop_order_overview_flow.py::test_export_has_no_personal_fields_and_is_logged`, `test_shop_order_overview_flow.py::test_cancel_only_before_printful_and_notes` |
| **Formeln im CSV-Export** | Eine Zelle, die eine Tabellenkalkulation als Formel läse, bleibt Text (`services/csv_safe.py`). | `test_shop_order_overview_flow.py::test_export_has_no_personal_fields_and_is_logged` |
| **Statusmissbrauch** | Aktionen nur über die Statusmaschine, mit Grund und gelesener Version; ohne Zahlung keine Freigabe, nach dem Auftrag bei Printful kein Storno. | `test_shop_order_overview_flow.py::test_detail_is_logged_and_actions_go_through_the_status_machine`, `test_shop_order_overview_flow.py::test_cancel_only_before_printful_and_notes`, `test_shop_order_overview_flow.py::test_unpaid_failed_order_goes_back_to_payment_not_to_release` |
| **Druckdateien** | Öffentlich sind nur die Druckdatei-Adresse und der Webhook. Die Adresse hat einen Zufallsschlüssel mit 256 Bit, nichts lässt sich auflisten; ausgeliefert wird nur das neu kodierte PNG mit `nosniff`; nginx protokolliert die Adresse gekürzt. | `test_shop_admin_flow.py::test_the_only_public_shop_routes_are_the_print_file_and_the_webhook_for_printful`, `test_shop_print_files_flow.py::test_the_public_address_is_not_guessable_and_nothing_can_be_listed`, `test_shop_print_files_flow.py::test_nginx_logs_the_print_file_address_only_redacted_and_sends_no_referrer`, `test_shop_print_files_flow.py::test_a_new_file_is_a_new_version_with_a_new_address_and_the_old_one_stays` (`nosniff`), `test_shop_designs_flow.py::test_metadata_is_stripped_and_transparency_is_kept` (neu kodiert) |
| **Überlastung** | Drosselung je Konto für jede Vorschau (Aufbau, Fläche, Beispielname, Gamertag), Testdateien und Schätzungen bei Printful; der Webhook je Adresse vor jeder Prüfung. Größenlimits für Webhook (64 KB) und Gamertag-Anfragen. Warenkorb, Betrag und Bestellen der Kasse je Konto (#1714, `shop_buyer_routes.LIMITS`), höchstens 16 KB je Anfrage. | `test_shop_security_flow.py::test_the_print_preview_is_rate_limited_per_account`, `test_shop_security_flow.py::test_the_gamertag_preview_and_test_files_are_rate_limited_per_account`, `test_shop_security_flow.py::test_the_webhook_is_rate_limited_per_address_before_anything_is_read`, `test_shop_products_flow.py::test_the_draft_preview_is_rate_limited_per_account`, `test_shop_products_flow.py::test_the_name_sample_is_rate_limited_per_account`, `test_shop_gamertag_flow.py::test_oversized_requests_are_refused_before_the_body_is_read`, `test_shop_security_flow.py::test_the_price_estimate_is_rate_limited_per_account`, `test_shop_printful_webhooks_unit.py::test_the_route_is_closed_without_secret_rejects_bad_signatures_and_applies_good_ones` (Webhook über 64 KB: 413), `test_shop_checkout_flow.py::test_cart_quote_and_order_are_rate_limited_per_account` |
| **Geheimnisse** | Printful-Schlüssel und Webhook-Geheimnis nur verschlüsselt gespeichert und nie wieder angezeigt; im Modell keine Bank- oder Zugangsdaten. | `test_shop_config_flow.py::test_the_printful_key_is_stored_encrypted_and_never_shown_again`, `test_shop_printful_webhooks_unit.py::test_the_webhook_secret_is_stored_encrypted_and_checked`, `test_shop_model_unit.py::test_the_model_has_no_field_for_bank_or_access_data` |
| **CSRF** | Keine Shop-Route ist von der CSRF-Prüfung ausgenommen: Schreiben aus einer Browser-Sitzung braucht das Token, fremde Seiten kommen nicht durch. | `test_shop_security_flow.py::test_shop_writes_from_a_browser_session_need_the_csrf_token` |

**Stand der Prüfung (10.12.2026):** keine offenen Befunde mit hoher Schwere. Mit der Kasse (#1714) erledigt: die Sichtbarkeit in
`place_order` (siehe Warenkorb oben) und der Negativtest mit fremder Bestellkennung.
Mockups für Käufer (#1710): Standardbilder liefert der Shop selbst aus (je Adresse gedrosselt, 600 je Minute); das
Das Gamertag-Mockup in der Kasse ist je Käufer gedrosselt (Anfragen und offene Aufträge, siehe „Mockups und
Produktbilder“) und teilt sich das Fenster zu Printful mit den Produkt-Mockups.

## Einstellungen, Stufen und Notschalter (#1706)

Code: `backend/services/shop_config.py` (ein Dokument `settings` mit `id = "shop"`), `shop_access.py` (wer sieht den
Shop), Verbindungstest über den Printful-Adapter (`printful_client.py`, unten). Entscheidung des Obmanns vom 27.10.2026: **Stufen statt
„Aus/Vorschau/Live“.**

| Stufe | Wer sieht den Shop | Wer darf sie einschalten |
| --- | --- | --- |
| Aus (Vorgabe) | niemand | Finanzen |
| Nur Admins (Test) | Finanzen, Club-Admin, Superadmin (mit Zwei-Faktor) | Finanzen |
| Vereinsmitglieder | aktive Mitgliedschaft (auch Ehrenmitglieder) und die Finanzen | Finanzen |
| Öffentlich | alle, auch ohne Anmeldung | nur Superadmin, nur mit „Steuer geklärt“ |

- **„Steuer geklärt“** (#1701) ist ein eigener Schalter, nur Superadmin, mit Pflicht-Grund. Fehlt er, ist „Öffentlich“
  im Admin gesperrt (mit Hinweis) und die Route antwortet 409 (Finanzen ohne Superadmin: 403). Zurücknehmen geht nur,
  wenn der Shop nicht öffentlich ist. Absenken der Stufe ist nie gesperrt.
- **Steuerregeln** (#1701, `shipping_tax_profile`, `invoice_tax_note`, `revenue_limit_cents`): das Ergebnis der
  steuerlichen Klärung (Fragen und Regeln in [`docs/ABRECHNUNG.md`](ABRECHNUNG.md), Abschnitt „Steuerliche Klärung des
  Shops“). Das Steuerprofil für Versand und Zusatzkosten (`pricing.TAX_PROFILES`, leer = offen) friert `place_order`
  als `frozen.tax_profile` ein (ohne Regel wie bisher das gemeinsame Profil der Artikel), den Pflichttext (eine Zeile,
  höchstens 300 Zeichen) als `frozen.tax_note`; `shop_billing` gibt ihn in den Snapshot, `dolibarr_billing` in den
  öffentlichen Vermerk. „Steuer geklärt“ freigeben verlangt das Profil und „Steuersätze geprüft“ (`tax_confirmed_at`
  der Rechnungsangaben, #322) - sonst 409; solange freigegeben, lässt sich das Profil nicht leeren.
- **Umsatzwarnung** (#1701): `shop_config.annual_revenue` summiert `frozen.total_cents` aller Bestellungen des
  Wiener Kalenderjahrs ohne `cancelled`, `expired`, `returned` und ohne Vereinsbestellungen
  (`UNBILLED_SOURCES`). Mit Grenze zeigt `GET /api/admin/shop/config` unter `revenue` Summe, Prozent und ab 90 % eine
  Warnung (`warning`, `reached` ab 100 %). Die Warnung sperrt nichts - die Folgen entscheidet die Buchhaltung.
  Gezählt wird ab dem Bestellen, also auch noch unbezahlte Bestellungen (`placed`, `awaiting_payment`): die Warnung
  soll früh kommen, und eine Bestellung, die nicht bezahlt wird, fällt mit Storno oder Ablauf wieder heraus.
  `failed` zählt mit: „Fehler“ ist ein Haltestand, aus dem bezahlte oder versendete Bestellungen mit „Erneut
  versuchen“ weitergehen. `returned` zählt nicht, auch wenn eine Retoure nicht erstattet wird - die Warnung rechnet
  keine Erstattungen nach. Profil, Pflichttext und Grenze ändern sich nur mit Grund (sonst 400).
- **Sicher bei Unsinn:** eine unbekannte Stufe in der Datenbank und „Öffentlich“ ohne Freigabe gelten als „Aus“.
- **Helfer für die Shop-Seiten (#1712):** `shop_access.can_view_shop(db, user)`; als Wächter
  `Depends(shop_access.require_shop_viewer())` – wer nicht darf, bekommt 404. Öffentliche Shop-Routen brauchen dann
  eine bewusste Erweiterung von Regel 3 in `scripts/check-code-patterns.py`.
- **Notschalter „Bestellungen an Printful senden“** (Vorgabe aus) hängt nicht an der Stufe. Jeder Aufruf bei Printful,
  der Geld kostet (Bestätigen), ruft vorher `shop_config.require_printful_writes(db)`; aus heißt
  `PrintfulWritesBlocked`, nichts geht hinaus. Einschalten nur mit lesbarem Schlüssel; wer den Schlüssel entfernt,
  schaltet ihn mit aus. **Entwürfe** (anlegen, löschen, Druckdateien) kosten nichts und brauchen nur
  `shop_config.require_printful_drafts(db)`: Stufe ab „Nur Admins (Test)“ und lesbarer Schlüssel, sonst
  `PrintfulDraftsBlocked` - auch bei ausgeschaltetem Notschalter (#2062).
- **Preise:** Mitglieder zahlen, was der Verein an Printful zahlt - **brutto**: Ware, Versand und Steuer aus der
  Kostenschätzung von Printful (#2135, Abschnitt [Bruttopreise](#bruttopreise-2135)); ihr Aufschlag ist fest 0. Der
  öffentliche Preis ist dieser Bruttobetrag plus Aufschlag: ein fester Betrag je Artikel (Vorgabe 0, höchstens 100 €),
  nur bei der Kaufart `public`. Trägt ein Produkt einen eigenen Aufschlag, **ersetzt** er den allgemeinen (Entscheidung
  zu #1707, vorher wurden beide addiert) - auch ein eigener Aufschlag von 0 €; leer heißt „der allgemeine gilt“.
  `place_order` friert den Betrag ein.
- **Versand:** nur nach Österreich (`SHIPPING_COUNTRIES = ("AT",)`, `place_order` lehnt andere Lieferländer ab). Mit
  Schätzung kommt der Versand von Printful (je Bestellung einmal, mehrere Artikel teilen ihn). Im **Rückfall**
  bestimmt ihn `place_order` wie bisher: der Aufrufer gibt nur `shipping_estimate_cents` (die Schätzung von Printful
  oder `None`), `shipping_cents(config, schätzung)` nimmt die Schätzung, sonst die **Ersatzpauschale**; fehlt auch die
  (Vorgabe: keine), wird nicht bestellt – kein Versand zum Nulltarif. 0 € nur, wenn die Schätzung ausdrücklich 0 ist.
  Eingefroren werden Betrag und Herkunft (`frozen.shipping_source`: `estimate` oder `fallback`).
  **Wer zahlt** (Entscheidung Obmann zu #1715, 07.12.2026): Käufer ohne Mitgliedschaft zahlen den Versand; Mitglieder
  zahlen ihn ohnehin über den Bruttobetrag von Printful (#2135). Einen Schalter „weitergeben/anteilig/pauschal“ gibt es
  deshalb nicht – der Versand wird immer weitergegeben und steht als eigene Zeile auf der Rechnung (`invoice_lines`).
- **Lieferzeit** (#1715): Mit jeder Schätzung des Warenkorbs fragt der Shop Printful nach der Lieferzeit der Versandart
  `STANDARD` (`PrintfulClient.delivery_estimate`, `POST /v2/shipping-rates`, hinaus gehen nur Land, PLZ, Variante,
  Menge, Druckfläche mit Technik und Produktoptionen – keine Datei, keine Person). Kasse und Bestellung tragen sie als
  `delivery` (`min_days`/`max_days`: nur Transport, `min_date`/`max_date`: mit Produktion, `estimated_at`); die
  Bestellung friert sie ein (`frozen.delivery`). Fehlt die Antwort oder sind die Felder leer bzw. unplausibel, bleibt das
  Feld leer – eine Lieferzeit hält keine Kasse und keine Bestellung auf.
- **Ausfall der Schätzung** (#1715): Antwortet Printful nicht, läuft die Bestellung mit der Ersatzpauschale weiter
  (`shipping_source = "fallback"`) und bekommt das Ereignis `order.shipping_fallback` (mit dem Betrag) – so sieht der
  Kassier, welche Bestellungen mit Pauschale liefen. Die Abweichung zum echten Versand fängt die Prüfung vor dem
  Auslösen (`assess`) ab.
- **Zahlungserinnerungen** (`payment_reminder_days`, #1722): Tage ab Rechnung, Vorgabe 10 und 17, bis zu 3
  verschiedene ganze Tage von 1 bis 60, leer heißt „keine Erinnerung“. Unsinn in der Datenbank gilt als Vorgabe. Die
  Kasse friert die Tage beim Bestellen ein (`shop_checkout.payment_rules`) – eine Änderung wirkt nur auf neue
  Bestellungen. Die Rechtstexte (#1702) nennen 10 und 17 Tage; wer die Tage ändert, passt sie dort mit an.
- **Toleranz bei Preisänderung** (`price_tolerance_cents`, #2135): Vorgabe 0,50 €, 0 bis 100 €. Schätzt Printful vor
  dem Auslösen um mehr als diesen Betrag teurer, geht die Bestellung an die Leitung („Preis geändert“). 0 € heißt: jede
  Verteuerung prüft die Leitung.
- **Printful-Zugang:** Schlüssel verschlüsselt mit `SETTINGS_ENCRYPTION_KEY` (`secret_store`), nie wieder angezeigt –
  nur „hinterlegt seit … von …“. Hinterlegen und Entfernen braucht zusätzlich den Bereich System. „Verbindung testen“
  ruft über den Adapter genau einmal lesend `GET https://api.printful.com/v2/stores` auf und merkt sich Zeitpunkt,
  ja/nein und Ursache.
- **Betrieb → Checks** zeigt „Shop“: Stufe, Notschalter, Schlüssel (hinterlegt, fehlt, nicht lesbar) und die Ursache
  eines gescheiterten Verbindungstests. Rot nur, wenn Bestellungen hinausgehen sollen, es aber nicht können. Weitere
  Shop-Prüfungen und die Sperre nach einer Wiederherstellung: [Betrieb und Wiederherstellung](#betrieb-und-wiederherstellung-1730).

| Route (alle `require_area("finance")`) | Zweck |
| --- | --- |
| `GET /api/admin/shop/config` | Einstellungen, Stufen mit Sperre, Rechte – ohne Schlüssel |
| `PATCH /api/admin/shop/config` | Stufe, Notschalter, öffentlicher Aufschlag, Ersatzpauschale, Mindestpreis, Toleranz bei Preisänderung (#2135), Erinnerungstage (#1722), Steuerregeln (#1701) (mit Grund) |
| `PUT /api/admin/shop/config/tax-clearance` | „Steuer geklärt“ setzen oder zurücknehmen (nur Superadmin, mit Grund; Freigabe nur mit Steuerprofil für Versand und „Steuersätze geprüft“) |
| `PUT /api/admin/shop/config/printful-key` | Schlüssel hinterlegen (zusätzlich System, mit Grund) |
| `POST /api/admin/shop/config/printful-key/remove` | Schlüssel entfernen (zusätzlich System, mit Grund) |
| `POST /api/admin/shop/config/printful-test` | Verbindung testen (nur lesen) |

Neue Umgebungswerte braucht es nicht: der Schlüssel liegt verschlüsselt in der Datenbank. Offen aus #1706: die
Dolibarr-Zahlungsbedingung für den Shop; die Erinnerungstage sind mit #1722 einstellbar.


## Designs und Druckdateien (#1708)

Code: `backend/services/shop_designs.py`, Routen `backend/routes/shop_design_routes.py` (Admin) und
`shop_print_file_routes.py` (öffentlich für Printful), Seite `frontend/src/pages/admin/AdminShopDesignsPage.jsx`
(Verwaltung → Finanzen → Shop → Reiter **Motive**). Käufer laden nie etwas hoch; Druckdateien kommen nur von den
Finanzen. Seit #2069 ist ein Design ein **Motiv** mit Fassungen für dunkle und helle Shirts, SVG bevorzugt - Abschnitt
[Motive](#motive-2069).

**Upload** (nur Finanzen mit Zwei-Faktor, mit Grund, Protokoll `shop.design.add`):

- **PNG oder JPG**, höchstens 50 MB (`SHOP_DESIGN_MAX_MB`) und 40 Millionen Pixel, seit #2069 auch **SVG** (bis 2 MB,
  streng bereinigt, auch als `.png` getarnt wird es als SVG geprüft). WebP, GIF, PDF, animierte PNG und
  16-Bit-Graustufen werden mit Text abgelehnt.
- **Limit am Eingang:** `services/body_limits.py` lehnt die Upload-Route mit 413 ab, sobald `Content-Length` mehr als
  50 MB plus 256 KB Formular sagt - oder beim Mitzählen, wenn die Angabe fehlt -, bevor FastAPI etwas in eine
  Zwischendatei schreibt. nginx begrenzt genau diese Route auf 51 MB (global sind 1700 MB für Videos erlaubt).
- **Neu kodiert:** Pillow liest die Pixel, ein eingebettetes Farbprofil wird nach sRGB umgerechnet, dann entsteht aus
  den nackten Pixeln ein neues PNG. EXIF, GPS, Texte, Profile und Anhänge der Originaldatei kommen nicht mit; das
  Original wird nicht gespeichert. **Transparenz bleibt** (RGBA). Ein JPG wird zum PNG ohne Transparenz - die Seite
  warnt, dass dann der Hintergrund mitgedruckt wird. Im PNG steht nur die DPI bei der Druckbreite.
- Anders als die übrigen Bild-Uploads wird **nicht verkleinert**: Druckdateien brauchen ihre volle Auflösung.

**Prüfung je Platzierung.** Je Platzierung eine einstellbare Vorgabe (Dokument `settings` mit
`id = "shop_design_placements"`, Protokoll `shop.design.placement` mit vorher/nachher): Druckbreite, Breite und Höhe
des Druckbereichs (Zoll) und Mindest-DPI. DPI = Pixelbreite / Druckbreite; die Höhe folgt aus dem Seitenverhältnis.

| Platzierung | Druckbreite | Druckbereich | Mindest-DPI |
| --- | --- | --- | --- |
| Brust rechts (vom Träger aus) – Löwe | 3,5 Zoll (8,9 cm) | 5 × 5 Zoll (12,7 × 12,7 cm) | 300 |
| Brust links (vom Träger aus) – Namensfeld | 3,5 Zoll (8,9 cm) | 5 × 5 Zoll (12,7 × 12,7 cm) | 300 |
| Rücken, Vorderseite groß | 10 Zoll (25,4 cm) | 12 × 16 Zoll (30,5 × 40,6 cm) | 300 |
| Ärmel links/rechts | 3 Zoll (7,6 cm) | 3,5 × 3,5 Zoll (8,9 × 8,9 cm) | 300 |
| Innenetikett | 2,5 Zoll (6,4 cm) | 3 × 3 Zoll (7,6 × 7,6 cm) | 300 |

Die Vorgaben stammen aus dem Testshirt (Löwe 3,5 Zoll); die Druckbereiche sind vorsichtig gewählt und mit Printful zu
bestätigen (#1700). Printful nimmt ab 150 DPI, der Verein verlangt 300. Zu wenig wird abgelehnt, etwa: „Zu wenig
Auflösung: bei 3,5 Zoll (8,9 cm) Breite hat die Datei nur 150 DPI, nötig sind 300. Dafür braucht sie mindestens 1050
Pixel Breite“; ebenso ein Motiv, das bei der Druckbreite höher wird als der Druckbereich. Die **Ampel** im Admin rechnet
immer mit der geltenden Vorgabe: **Gut** (ab 120 % der Mindest-DPI), **Knapp** (darunter), **Reicht nicht** (zu wenig
oder zu hoch, etwa nach einer geänderten Vorgabe). Jede Version behält die Maße, mit denen sie geprüft wurde.

**Versionen.** Jede neue Datei ist eine neue Version (`shop_catalog.add_design_version`) mit SHA-256 der gespeicherten
Datei, eigener Datei auf der Platte (`UPLOAD_DIR/shop-designs/<zufällig>.png`, mit `xb` angelegt - nie überschrieben)
und eigenem Zufallsschlüssel. Dieselbe Datei wie die aktuelle Version ergibt keine neue (409). Eine Bestellung friert
`design_key`, `version` und `sha256` ein und behält damit ihre Version samt Adresse. Ein Design behält seine
Platzierung; für eine andere Platzierung gibt es ein eigenes Design.

**Öffentliche Adresse für Printful:** `GET /api/shop/print-files/<public_id>/<design>-v<version>.png` (auch `HEAD`,
nur Kopfzeilen - Abrufdienste fragen oft erst so nach Art und Größe, #2196)

- `public_id` = `secrets.token_urlsafe(32)` (256 Bit), je Version neu, unabhängig von Design, Version und Prüfsumme.
  Die Version steht im Namen, damit Printful eine neue Datei nicht aus dem Zwischenspeicher nimmt.
- Schlüssel **und** Name müssen genau passen; sonst - auch bei abgeschalteter Version - dieselbe 404. Keine Liste,
  kein Verzeichnis, keine Aufzählung; der Schlüssel steht nicht im Protokoll.
- Ausgeliefert wird nur die fertige Druckdatei als `image/png` mit `nosniff`, `no-store`, `noindex` und
  `Content-Security-Policy: default-src 'none'; sandbox` und `Referrer-Policy: no-referrer` (die globale Middleware
  überschreibt eine strengere Regel einer Route nicht mehr).
- **Nicht in den Protokollen:** Uvicorns Zugriffsprotokoll kürzt den Pfad zu `/api/shop/print-files/***/…`
  (`log_safe.SecretPathFilter`). nginx schreibt für diesen Pfad das Format `tls_redacted` (wie `main`, mit gekürzter
  Anfragezeile) und Fehlerzeilen nur ab `crit`, weil nginx-Fehlerzeilen die volle Anfrage nennen.
- Unabhängig von Stufe und Notschalter: Printful braucht die Dateien auch für Testentwürfe (#2062) und bestehende
  Bestellungen. Im Admin kopiert „Adresse für Printful“ die volle Adresse (`PUBLIC_BACKEND_URL`, `PUBLIC_BASE_URL`
  oder `FRONTEND_URL` davor). Hochladen zu Printful übernimmt der Adapter (#1705) über diese Adresse.
- Bewusste Ausnahme in Regel 3 (`scripts/check-code-patterns.py`, `PUBLIC_SHOP_ROUTES`), Tests in
  `test_code_patterns_unit.py` und `test_shop_print_files_flow.py`.

**Aufbewahrung (vorbereitet, nichts wird automatisch gelöscht).** `shop_designs.retention_plan(db)` ist ein Bericht:

- Die neueste Version eines Designs bleibt öffentlich.
- Eine ältere Version, auf die eine Bestellung zeigt, bleibt öffentlich - bis die Statusmaschine (#1716)
  „abgeschlossen“ kennt; dann gilt die Frist ab Abschluss.
- Eine ältere Version ohne Bestellung darf 90 Tage nach ihrer Ablösung abgeschaltet werden (`public_disabled_at`
  setzen; die Adresse antwortet dann 404). Die Datei bleibt für den Nachweis liegen.
- Motive und Grunddateien (ohne Namen) löscht nichts automatisch. Für **Bestelldateien mit Gamertag oder
  Vereinsnummer** gilt seit #1731 eine Frist: 90 Tage nach Abschluss der Bestellung löscht der Job `ops_retention`
  Datei, Adresse und Inhaltsangaben (`services/shop_retention.py`, Ereignis `order.files_erased`; siehe
  `DATA_PROTECTION.md`).

**Shirtfarben.** Ein Design gilt für eine Liste von Shirtfarben (`garment_colors`, Schreibweise wie an den Varianten,
Groß-/Kleinschreibung egal) - etwa `loewe-weiss` für Schwarz und Navy, `loewe-schwarz` für Weiß und Hellgrau. Je
Platzierung gehört eine Farbe zu höchstens einem Design (sonst 409) - atomar über `shop_design_colors` mit eindeutigem
Index, auch bei zwei gleichzeitigen Änderungen. Die Produktverwaltung (#1707) fragt
`shop_designs.design_for_color(db, platzierung, farbe)` und bekommt Design und neueste Version - oder `None`, dann ist
die Variante ohne Druckdatei. **Seit #2069 ist die Liste freiwillig:** die Fassung je Shirtfarbe wählt die Helligkeit
(Abschnitt [Motive](#motive-2069)); eine Farbe in `garment_colors` druckt wie bisher immer die Hauptdatei.

| Route (alle `require_area("finance")`) | Zweck |
| --- | --- |
| `GET /api/admin/shop/designs` | Motive mit Versionen, Ampel, Adressen, Zustand für helle Shirts, Paar-Zustand (`pair_stale`); Druckbereiche je Platzierung; Ersatzfarbe, Schwelle und Schwellen der Paar-Prüfung |
| `POST /api/admin/shop/designs/upload` | Datei hochladen (Formular: `file`, `design_key`, `reason`, `variant` `dark`/`light`; neues Motiv dazu `title`, `placement`, freiwillig `garment_colors`) |
| `POST /api/admin/shop/designs/pair-check` | Paar nur prüfen, speichert nichts (Formular: `file_dark`, `file_light`, `design_key` bzw. bei neuem Motiv `placement`, `auto_assign`; gebremst) (#2084) |
| `POST /api/admin/shop/designs/upload-pair` | Beide Fassungen in einem Schritt (Formular wie `upload`, aber `file_dark` und `file_light`, dazu `auto_assign`, `confirm_warnings`) (#2084) |
| `PATCH /api/admin/shop/designs/{design_key}` | Titel, feste Shirtfarben, Ausnahmen je Shirtfarbe (`color_variants`), Notiz (Grund optional) |
| `POST /api/admin/shop/designs/{design_key}/light-auto` | Fassung für helle Shirts zurück auf automatisch bzw. jetzt erzeugen (#2069) |
| `PUT /api/admin/shop/designs/motif-settings` | Ersatzfarbe `light_ink` und Helligkeits-Schwelle `threshold` (#2069), Schwellen der Paar-Prüfung (#2084) |
| `PUT /api/admin/shop/designs/placements/{placement}` | Druckbreite, Druckbereich, Mindest-DPI in Zoll (Grund optional) |

Nicht in Teil 1 von #1708: der Editor mit Ebenen, Hilfslinien und Ziehen - gebaut in Schritt 3 der Produktverwaltung
(#2069, #2117, Größe am Griff und DPI live mit #1708 Teil 2, Abschnitt „Aufbau je Produkt“), die Gamertag-Druckdatei
(#1711), Mockups (#1710) und das Hochladen zu Printful (#1705).

## Motive (#2069)

Code: `backend/services/svg_safe.py` (gemeinsamer SVG-Baustein, auch für das Branding), `backend/services/shop_motifs.py`
(Fassungen, Shirtfarbe → Fassung, Upload und Ansicht für den Admin, Schnittstelle für Druckdateien, Migration 14) auf
den Bausteinen in `shop_designs.py` (Ablage, Prüfung, Versionen), Seite `AdminShopDesignsPage.jsx` (Reiter **Motive**). Ziel des Obmanns (27.10.2026): die
Vereinslogos als echte Vektor-SVGs einmal hochladen, die Fassung für helle Shirts entsteht automatisch. Mitglieder und
Benutzer laden weiter nur PNG/JPG (Bild-Uploads ohne SVG, [BETRIEB.md](BETRIEB.md)).

**Ein Motiv, zwei Fassungen.**

- **Für dunkle Shirts** (`variant = "dark"`) ist die Hauptdatei: SVG bevorzugt, PNG/JPG wie bisher.
- **Für helle Shirts** (`variant = "light"`) gilt die eigene Datei, wenn es eine gibt (`light_mode = "file"`, hat
  Vorrang), sonst die automatische Fassung (`light_mode = "auto"`, Vorgabe): Weiß (`#ffffff`) wird durch die
  **Ersatzfarbe** ersetzt (Vorgabe `#111111`, einstellbar), alle anderen Farben - etwa das Vereinsblau `#27aae1` -
  bleiben. Bei SVG über `svg_safe.recolor`; bei PNG nur, wenn es sauber geht: durchsichtiger Hintergrund und keine
  Grautöne (sonst der Hinweis „bitte eigene Datei für helle Shirts“). Enthält ein Motiv kein Weiß, gilt die Hauptdatei
  auch für helle Shirts.
- Jede Fassung ist eine eigene **Version** (`origin`: `upload` oder `auto_light`, bei automatischen `derived_from`
  und `recolor`) mit Prüfsumme, Datei und Zufallsadresse wie in #1708; die Nummer zählt über beide Fassungen.
  `shop_catalog.latest_design` liefert nur die Hauptdatei. Eine neue Hauptdatei oder Ersatzfarbe erzeugt eine neue
  automatische Fassung; Bestellungen behalten ihre Version. Die Aufbewahrung rechnet je Fassung.
- Ein SVG wird für die Druckdatei mit der Druckbreite der Platzierung und mindestens 300 DPI (bzw. 120 % der Mindest-DPI)
  gerastert; das bereinigte SVG liegt daneben (`UPLOAD_DIR/shop-designs/<zufällig>.svg`) und wird **nie** ausgeliefert -
  die Adresse für Printful liefert nur `*.png`.

**SVG: strenge Bereinigung** (`svg_safe.sanitize`, Vorgabe `strict=True`).

- Gelesen mit `defusedxml`: DOCTYPE, Entities (XXE, „Billion Laughs“) und externe DTDs lehnt der Leser ab.
- Positivliste der Elemente: `svg`, `g`, `defs`, `symbol`, `title`, `desc`, `path`, `rect`, `circle`, `ellipse`,
  `line`, `polyline`, `polygon`, `linearGradient`, `radialGradient`, `stop`, `clipPath`, `mask`, `use` (nur `#id`) und
  `style` (Regel für Regel neu gebaut), dazu die üblichen Darstellungsattribute; Werte werden nach ihrer Art geprüft,
  `url()` und `href` nur auf `#id`. Unbekanntes Harmloses (Metadaten von Inkscape oder Illustrator) fällt still weg.
- **Abgelehnt mit Fund** (feste Wörter, nie Text aus der Datei): eingebettetes Pixelbild (`<image>`, „Kein echtes
  Vektor-SVG – enthält ein Pixelbild.“), Skript (`<script>`, `javascript:`), Ereignis-Attribute (`on…`),
  eingebettetes HTML (`foreignObject`, `iframe`), Verweise nach außen (`href`, `xml:base`, XInclude,
  Stylesheet-Anweisung), eingebettete Daten (`data:`), Stylesheet mit `@import`, `@font-face`, `url()` nach außen oder
  Ausdrücken, und Schrift als Text (für den Druck in Pfade umwandeln - so zeichnet jeder Rechner gleich).
- Grenzen: 2 MB (`MAX_SVG_UPLOAD_MB`, zu groß: 413), 4000 Elemente (auch über `use` vervielfacht), Tiefe, Masken,
  Pfadzahlen; Zeichnen in eigenem Prozess mit Zeit- und Speichergrenze ([BETRIEB.md](BETRIEB.md)).
- Gespeichert wird nur die neu geschriebene Fassung. Das Branding nutzt denselben Baustein **nachsichtig**
  (`strict=False`: Gefährliches fällt still weg) - bis der Umbau der Logo-Felder (#2073) auf streng umstellt.

**Umfärben, Analyse, Rastern** (`svg_safe`):

- `recolor(svg, {"#ffffff": "#111111"})` ersetzt in `fill`, `stroke`, `stop-color` und `color` - als Attribut, im
  `style`-Attribut und im `<style>`-Block, nie in Selektoren, Kennungen oder `url(#…)`. `#fff`, `#FFFFFF`, `white` und
  `rgb(255,255,255)` gelten als dieselbe Farbe; Alpha bleibt.
- `analyze(svg)`: angenommen ja/nein mit Funden, echtes Vektor-SVG ja/nein, viewBox, Seitenverhältnis, Farben
  (häufigste zuerst; Formen ohne Füllangabe zeichnet ein SVG schwarz, die stehen nicht in der Liste).
- `rasterize(svg, width_px=…)` bzw. `height_px=…`, `dpi=…`: PNG in genau dieser Größe, Seitenverhältnis erhalten,
  Hintergrund durchsichtig, im PNG nur die DPI, ohne Systemschriften; gleiche Eingabe, gleiche Bytes.

**Shirtfarbe → Fassung.** `shop_motifs.variant_for_garment(farbwert, color=…, threshold=…, exceptions=…)` liefert
`dark` oder `light`: eine **Ausnahme** mit demselben Farbnamen geht vor (am Motiv, `color_variants`, danach die festen
Shirtfarben `garment_colors` mit der Hauptdatei), sonst die **relative Luminanz** des Printful-Farbwerts
(`color_code`) gegen die Schwelle (Vorgabe 0,18 - darunter Schwarz, Navy, Rot, Royal; darüber Weiß, Grau meliert,
Gelb). Ohne Farbwert und ohne Ausnahme gilt die Hauptdatei wie vor #2069. `file_for_garment(db, motiv, color=…,
color_hex=…)` liefert die Version - die Bestellung (`shop_orders`, mit Platzierungen wie über die ältere
Einzel-Druckdatei `design_key`) friert genau diese ein, die Vorab-Prüfung der Produktverwaltung prüft genau diese.
Wurde für ein Motiv noch nie eine Fassung für helle Shirts erzeugt (Designs von vor #2069), druckt es wie bisher die
Hauptdatei; sonst ist eine Farbe ohne passende Fassung nicht bestellbar.

**Einstellungen** (Dokument `settings` mit `id = "shop_motifs"`, Protokoll `shop.motif.settings` mit
vorher/nachher): Ersatzfarbe `light_ink` (`#rrggbb`, nicht Weiß) und Schwelle `threshold` (0,02 bis 0,9). Eine neue
Ersatzfarbe erzeugt die automatischen Fassungen aller Motive neu. Dazu die Schwellen der Paar-Prüfung (#2084, Abschnitt
unten).

**Schnittstelle für die Druckdateien (Teil B):**

```python
png = await shop_motifs.render_motif_png(db, "loewe", "light", width_px=1800, dpi=150)          # geltende Fassung
png = await shop_motifs.render_motif_png(db, "loewe", "light", width_px=1800, dpi=150, version=7)  # eingefroren
info = await shop_motifs.motif_info(db, "loewe", "light")  # Version, Format, is_vector, Pixel, Seitenverhältnis
variant = shop_motifs.variant_for_garment("#0c0c0c", color="Black", threshold=..., exceptions=...)
```

- Transparentes PNG in genau `width_px` Breite, Seitenverhältnis erhalten, im PNG nur `dpi`; deterministisch (gleiche
  Version und Größe, gleiche Bytes). SVG-Fassungen werden aus dem bereinigten SVG neu gerastert (scharf in jeder
  Größe), PNG-Fassungen skaliert - wie fein das ist, sagt `motif_info` (Pixel der gespeicherten Datei).
- `variant`: `dark` oder `light` (eigene Datei, automatische Fassung oder - ohne Weiß - die Hauptdatei).
- `LookupError`, wenn es die Fassung nicht gibt (etwa „für helle Shirts“ bei einem PNG, das sich nicht umfärben
  ließ); `ValueError` bei unsinnigen Eingaben (Variante, Breite 1 bis 20000, DPI 1 bis 2400). Asynchron; gerastert
  wird in einem eigenen Prozess (`svg_raster_worker.py`).

**Admin, Reiter Motive.** Je Motiv nebeneinander die Vorschau auf dunklem Shirt (Schwarz) und hellem Shirt (Hellgrau),
dazu Format („echtes Vektor-SVG“ oder PNG/JPG), erkannte Farben, Maße, Ampel, Zustand für helle Shirts (eigene Datei,
automatisch, Hauptdatei, fehlt, noch nicht erzeugt) und der Versionsverlauf mit Fassung und Herkunft. Upload per Ziehen
und Loslassen oder Klicken, mit Wahl der Fassung; ein abgelehntes SVG zeigt am Formular, was gefunden wurde. Knöpfe
„Eigene Datei für helle Shirts“, „Hell-Variante erzeugen“ bzw. „Zurück auf automatisch“, Ausnahmen je Shirtfarbe und
die Einstellungen mit Beispiel-Shirtfarben. Der Grund ist überall optional.

**Motiv als Paar (#2084).** Der Obmann hat jedes Vereinslogo als zwei echte Vektor-SVGs: „auf Schwarz“ (für dunkle
Shirts, Hauptdatei) und „auf Weiß“ (für helle Shirts). Beide gehen in einem Schritt hoch; die Website prüft, ob sie
zusammenpassen, und verwendet sie dann automatisch (`light_mode = "file"`).

- **Admin:** im Upload-Kasten „Als Paar (hell + dunkel)“ mit zwei Feldern „Für dunkle Shirts“ und „Für helle Shirts“
  (auf dem Handy untereinander). Beide Dateien auf einmal in ein Feld gezogen (oder zusammen ausgewählt) ordnet der
  Server zu: die Datei mit mehr heller Fläche gilt für dunkle Shirts (`auto_assign`, Antwort `swapped`). Ohne
  durchsichtigen Hintergrund (JPG, PNG mit Fläche) tauscht er nicht und meldet `assign_uncertain` („Zuordnung unsicher –
  bitte prüfen“). „Tauschen“ dreht die Zuordnung und prüft neu; nur die Antwort der neuesten Prüfung zählt, eine ältere
  wird abgebrochen. Sind beide da, läuft die Prüfung sofort: Ampel mit Klartext je Prüfung, Vorschau beider Fassungen
  (vom Server gerastert) auf dunklem und hellem Shirt, gelbe Stellen magenta markiert. Rot sperrt „Paar speichern“, Gelb
  fragt im Seitenlayout nach - auch, wenn erst der Server beim Speichern Gelb meldet (409 mit Bericht). An der
  Motiv-Karte „Als Paar ersetzen“.
- **Paar-Prüfung** (`shop_motifs.pair_check`, beide Fassungen gleich groß gerastert, 512 px an der längeren Seite):

  | Prüfung | Ampel | Schwelle (Einstellung, Vorgabe, Bereich) |
  | --- | --- | --- |
  | Format: beide SVG oder beide Pixelbild (PNG/JPG); jede Datei reicht für den Druckbereich | Rot | - |
  | Seitenverhältnis (bei SVG aus der viewBox): „unterschiedliche Formate: 1,20 zu 1,35 – bitte gleiche Zeichenfläche verwenden“ | Rot | `pair_aspect_tolerance`, 0,02 (2 %), 0,005 bis 0,2 |
  | Umrisse: die gefüllten Außenumrisse (Silhouette: sichtbare Fläche ab 50 % Deckkraft, Closing um 21 px, Löcher von außen gefüllt) überdecken sich (IoU) - „Die Umrisse der beiden Fassungen weichen ab (x % gemeinsam) – sind das wirklich zwei Fassungen desselben Logos?“ | Gelb | `pair_min_overlap`, 0,85, 0,5 bis 0,99 |
  | Lage: der Rahmen der sichtbaren Fläche sitzt in beiden Dateien gleich (größte Kantenverschiebung je Breite bzw. Höhe) - „Logo sitzt in den Dateien unterschiedlich – Rand oder Position prüfen“ | Gelb | `pair_position_tolerance`, 0,03 (3 %), 0,005 bis 0,3 |
  | Kontrast: sehr Helles (Luma ab 225) in der Hell-Fassung bzw. sehr Dunkles (bis 40) in der Dunkel-Fassung, Anteil an der Fläche | Gelb, markiert | `pair_contrast_share`, 0,03 (3 %), 0,001 bis 0,5 |

  Ein ungültiges oder gefährliches SVG lehnt schon die Prüfung ab (wie beim einzelnen Upload, mit „Datei für dunkle
  bzw. helle Shirts (Name): …“). Die reine Prüfung (`pair-check`) rastert SVGs nur in 512 px - die Druckgröße folgt aus
  der viewBox (ein SVG erreicht jede DPI); voll gerastert wird erst beim Speichern, und nur für die Druckdatei - die
  Ampel rechnet dort mit demselben 512-px-Raster wie die Prüfung, damit beide dasselbe ergeben. Pixelbilder werden
  außerhalb der Ereignisschleife gelesen und kodiert.

  Warum Silhouette statt Tinte: die Fassung „auf Weiß“ der Vereinslogos ist zeichnerisch ein Negativ - ihre schwarzen
  Linien liegen in den Lücken der Fassung „auf Schwarz“. Über die Tinte deckte sich das echte Löwen-Paar nur zu 19 %,
  über die Silhouette zu 93 % (Lage 0,6 %), das Logo „hoch“ zu 96 %; ein anderes Motiv auf derselben Zeichenfläche
  liegt bei 44 bis 58 %. Die Vorgabe 85 % lässt Puffer für andere Vereinslogos.
- **Speichern** (`upload_pair`): Rot speichert nichts (400 mit Bericht `pair`). Gelb nur mit `confirm_warnings=true`,
  sonst 409 mit Bericht. Beide Versionen entstehen zuerst als `pending` (Hauptdatei `variant = "dark"`, dann die eigene
  Datei für helle Shirts `variant = "light"` mit `pair_of`) - unsichtbar für Bestellungen (`file_for_garment`,
  `latest_design`), Ansicht und Aufbewahrung. Erst wenn beide liegen, gilt `light_mode = "file"`, und beide werden
  zusammen freigeschaltet. Scheitert etwas, werden nur die noch nicht freigeschalteten Versionen samt Dateien entfernt
  (nie eine, auf die eine Bestellung zeigt), ein dabei neu angelegtes Motiv samt Farben ebenso, und das Motiv bekommt
  seine vorige Einstellung zurück. Ist eine Datei schon die aktuelle ihrer Fassung, bleibt deren Version; sind es beide
  und gilt genau dieses Paar schon, 409 - sonst (etwa nach „Zurück auf automatisch“) gilt es wieder. Protokoll
  `shop.design.pair` mit beiden Versionen, Ampel, Zuordnung und ob Warnungen bestätigt wurden.
- **Nach einem Absturz** mitten im Speichern: am Motiv steht `pair_pending` mit dem Stand davor. Der Zeitplan-Job
  `shop_pair_sweep` (kurz nach dem Start, dann alle 15 Minuten, `shop_motifs.sweep_pending`) entfernt `pending`-Versionen,
  die älter als 15 Minuten sind, samt Dateien - nie eine, auf die eine Bestellung zeigt -, setzt `light_mode` und
  `light_pair` zurück und entfernt ein dabei neu angelegtes, leeres Motiv. Ist der Stand davor nicht bekannt und zeigt
  `light_pair` auf eine entfernte Version, gilt wieder „automatisch“ (besser als „fehlt“). Motive, an denen gerade
  jemand hochlädt, bleiben bis zum nächsten Lauf unberührt.
- **Gleichzeitig:** je Motiv ein Upload zugleich, einzeln oder als Paar (MongoDB-Sperre `shop:motif:<kennung>`, sonst 409
  „Für dieses Motiv läuft gerade ein Upload.“); je Prozess eine Paar-Prüfung bzw. ein Paar-Speichern - wer bis zu 3 s
  wartet, kommt dran, sonst 429 „bitte gleich noch einmal“. So bleibt der gemeinsame Rasterplatz für Logos und
  Druckdateien frei.
- **Paar veraltet:** am Motiv merkt sich `light_pair` die zuletzt zusammengehörigen Versionen. Wird danach nur eine
  Fassung ersetzt, meldet `admin_view` je Motiv `pair_stale: true` und `pair` mit `dark_version`, `light_version` und
  `outdated`; die Karte fragt „… ist noch Version X – auch ersetzen?“ und belegt den Upload-Kasten vor. Ersetzt man die
  andere auch, ist das Paar wieder ganz. Bestellungen frieren wie bisher die gedruckte Fassung samt Version ein.
- **Grenzen:** je Datei wie beim einzelnen Upload (50 MB, SVG 2 MB), am Eingang zwei Dateien (`pair_body_limit`), in
  nginx ein eigener Block mit 101 MB für genau die beiden Pfade. Prüfen und Hochladen zusammen höchstens 20-mal je
  Minute und Person (`shop_pair_check`).

**Migration 14 `shop_motif_variants`** (läuft beim Start einmal; seit #2065 können in Produktion Designs liegen):

- Zuerst bekommen Designs „Hell-Variante automatisch“, und die bisherigen festen Zuordnungen - die Farbliste eines
  Designs und jede Zelle „Farbe → Design“ in den Produkten - werden **Ausnahmen „Hauptdatei“**: jede bisher zugeordnete
  Farbe druckt weiter die Datei, die sie hatte, auch eine helle Farbe. Erst danach werden Fassungen ohne Variante „für
  dunkle Shirts“. Vor und während der Migration druckt ein Design ohne erzeugte Hell-Fassung ohnehin die Hauptdatei -
  eine Bestellung im Zwischenstand scheitert nicht.
- Übernommen wird jede Zuordnung, **nie gekappt**. Im Admin sind je Motiv bis zu 200 Ausnahmen speicherbar (ein Produkt
  hat höchstens 80 Varianten); hat ein Motiv aus mehreren Produkten mehr, nennt der Trockenlauf es mit „ACHTUNG“.
- Neue automatische Fassungen entstehen nicht von selbst; „Hell-Variante erzeugen“ am Motiv.
- Mehrfach aufrufbar. Werkzeug mit Trockenlauf und Rückweg:

```bash
docker compose exec backend python scripts/shop_motifs.py                       # Trockenlauf: was sich ändert
docker compose exec backend python scripts/shop_motifs.py --anwenden            # anwenden (wie der Start)
docker compose exec backend python scripts/shop_motifs.py --abbauen             # Rückweg ansehen
docker compose exec backend python scripts/shop_motifs.py --abbauen --anwenden  # Rückweg ausführen
```

Der Rückweg entfernt Varianten, Einstellungen und Ausnahmen und trägt Migration 14 aus - nur, solange es **keine
Fassung für helle Shirts** gibt (die ältere Version würde sie als neueste Hauptdatei nehmen); sonst verweigert er
(Rückgabe 1). Farblisten und Dateien bleiben. Danach die ältere Version einspielen; sonst wendet der nächste Start die
Migration wieder an.

**Rechte:** wie alle Shop-Routen nur Finanzen mit Zwei-Faktor (Regel 3); das Branding bleibt bei seinen Rechten.

Offen für Teil B: Druckvorlagen je Produkt aus der Printful-API, Positions-Vorgaben und der Generator, der
`render_motif_png` in die Druckfläche setzt (dann wählt die Produktverwaltung je Platzierung nur noch das Motiv).
Offen für #2073: die Logo-Felder des Brandings auf `svg_safe` streng umstellen und die Hell-Variante dort nutzen.

## Produktverwaltung und Katalogabgleich (#1707, #1709)

Code: `backend/services/shop_products.py` (Aufbau, Prüfung, Stand, Ansicht), `shop_catalog_sync.py` (Abgleich),
`shop_costs.py` (Selbstkosten aus Einkauf und Aufpreisen),
Routen `backend/routes/shop_product_routes.py` (Schritte) und `shop_admin_routes.py` (Anlegen, Grunddaten, Lesen),
Seite `frontend/src/pages/admin/AdminShopProductsPage.jsx` (Verwaltung → Finanzen → Shop → Reiter **Produkte**).
Beispiel aus #2062: Gildan 5000 schwarz mit Löwe vorne rechts, Gamertag vorne links und Rückenlogo.

**Fünf Schritte** - jeder im Protokoll (Person, Zeit, was), jede Antwort die volle Ansicht samt Vorab-Prüfung. Der
Grund ist optional, **Pflicht nur beim Veröffentlichen** - dann geht das Produkt live (Entscheidung Obmann 27.10.2026):

1. **Produkt wählen:** Grunddaten (Titel, Beschreibung - bereinigt -, Sichtbarkeit, Personalisierung) und die
   Printful-Produkt - gefunden über die **Produktsuche** (Name, Marke, Modell, Kategorie oder Dashboard-Link, #2069),
   die Nummer von Hand nur im Notfall. Ein Produkt je Modell; Farben und Größen kommen in Schritt 2. Die Website lädt
   über den Adapter Produkt und Varianten (Größe, Farbe, Variantennummer, Lager, Druckflächen mit Maßen) und speichert
   einen Abzug - **ohne Preise** -, dazu die Druckvorlagen (#2069). Eine Variantennummer als Produktnummer findet
   Printful nicht - die Meldung sagt das. Ein anderes Printful-Produkt setzt Angebot und Technik zurück; vorhandene
   Varianten bleiben (Bestellungen zeigen auf sie), werden aber inaktiv.
2. **Farben und Größen:** Technik, Farben, Größen. Je Farbe × Größe eine Variante (SKU `PF<Printful-Variante>-<Produkt>`)
   mit Zuordnung zur Printful-Variante; danach holt der Abgleich die Einkaufspreise **nur für diese** (höchstens 80 je
   Produkt - je Variante ein Preisaufruf). Techniken heißen im Admin deutsch mit kurzer Erklärung unter der Auswahl
   (#2091, zentral in `frontend/src/lib/shopTechniques.js`: `dtg` DTG-Direktdruck, `dtfilm` DTF-Transfer (DTFlex),
   `embroidery` Stickerei …; unbekannte Schlüssel bleiben stehen). Vorgabe: gespeicherte Wahl, sonst der Standard von
   Printful (`default_technique`), sonst Direktdruck vor Transfer vor Stickerei - im Backend genauso
   (`shop_print_templates.TECHNIQUE_PREFERENCE`). **Farben heißen deutsch** (#2105, `services/shop_colors.py`):
   Tabelle der gängigen Printful-Farben, dann wortweise („Dark Grey“ → „Dunkelgrau“, „Heather …“ → „… meliert“),
   englisch nur als letzter Rückfall; „One size“ heißt „Einheitsgröße“. Je Farbe lässt sich in Schritt 2 eine eigene
   **Bezeichnung im Shop** setzen (`offer.color_labels`, höchstens 40 Zeichen, leer = Vorschlag, Protokoll
   `shop.product.offer`). Bezeichnungen sind eindeutig: zwei gleiche automatische bekommen den Printful-Namen in
   Klammern („Königsblau (Royal Blue)“), eine eigene, die schon eine andere angebotene Farbe trägt, lehnt Schritt 2
   ab. Der Printful-Name bleibt intern der Schlüssel (Varianten, Bestellungen, Druckdateien,
   Ausnahmen je Farbe) - angezeigt wird überall die Bezeichnung; gespeicherte Bezeichnungen einer Bestellung („Black /
   M“) zeigt die Bestellansicht über dieselbe Übersetzung (`variant_display`), ohne Datenänderung.
3. **Druckflächen** (seit #2069, Abschnitt „Druckvorlagen und Druckdateien“): je Printful-Fläche aus der Druckvorlage
   Motiv, Vorgabe-Position aus der Liste und Größe in cm; Gamertag bzw. Vereinsnummer als Platzhalter (Datei je
   Bestellung) nur mit passender Personalisierung. „Druckdateien erzeugen“ baut je Farbe die Datei in der exakten
   Pixelgröße von Printful. Die festen Zoll-Positionen von #1707 sind abgelöst.
4. **Preise** (seit #2135): je Variante **Printful brutto** (Ware) aus der Kostenschätzung für ein Stück nach
   Österreich, daraus der **Mitgliederpreis** (ohne Aufschlag), ein **Versandbeispiel AT** und der öffentliche Preis
   (Printful brutto plus Aufschlag; der eigene Aufschlag des Produkts ersetzt den allgemeinen). Die frühere
   Selbstkosten-Spalte heißt **Katalog netto (Prüfwert)**: Einkauf der Variante (Technik) plus Aufpreis jeder weiteren
   Printful-Druckfläche, eine Fläche im Grundpreis (`included_placement`, Vorgabe `front`). Sie zeigt **„prüfen“** nur,
   wenn Katalog und Schätzung (beide netto) stark auseinanderliegen - mehr als 10 % **und** mehr als 1 €. „Brutto bei
   Printful schätzen“ holt die Schätzungen neu (ändert keinen Preis); „Preise übernehmen“ schreibt Printful brutto in
   die Varianten - ohne Schätzung als Rückfall den Katalog netto. Nur so kommen Preise von Printful in den Shop.
5. **Prüfen und veröffentlichen:** Entwurf → **geprüft** → **veröffentlicht** → archiviert.

**Vorab-Prüfung** (`run_check`): Printful-Produkt geladen und nicht eingestellt; Farben und Größen gewählt;
Druckvorlage geladen und aktuell; Sichtbarkeit und Personalisierung passen zu den Platzhaltern; mindestens eine Fläche
mit Motiv; **jede angebotene Farbe hat an jeder Fläche eine gültige Druckdatei zum aktuellen Aufbau und zur aktuellen
Vorlage** (sonst nennt die Prüfung Fläche und Farbe, #2069); alle angebotenen Varianten lieferbar; Preis berechnet und übernommen (seit #2135 Printful brutto, ohne Schätzung der Katalog netto), ohne offene Preiswarnung und nicht
unter dem **Mindestpreis** (Einstellung `min_price_cents`, Vorgabe 1 €, unter Shop → Einstellungen → Preise). Dazu die
**Mockup-Prüfung** (#1710, Abschnitt [Mockups](#mockups-und-produktbilder-1710)): je angebotener Farbe ein aktuelles
Mockup; sonst nennt sie je Farbe, was fehlt (Druckdateien, noch keins, veraltet, läuft, fehlgeschlagen). „Geprüft“
braucht alles außer den Mockups, „veröffentlicht“ alles.

**Regeln:** Den Stand ändert nur `POST …/status` (ein gewöhnliches Speichern lehnt `status` ab). Ein geprüftes Produkt
fällt bei jeder Änderung des Aufbaus (auch der Personalisierung) zurück auf „Entwurf“; ein veröffentlichtes ändert man
erst nach dem Zurückziehen - nur „Preise übernehmen“ geht auch veröffentlicht. Archivierte Produkte bleiben lesbar.
„Öffentlich“ plus Personalisierung lehnt der Server immer ab.

**Die alten Wege halten dieselben Regeln** (`PATCH /products/{id}`, `POST /products/{id}/variants`,
`PATCH /variants/{id}`, Printful-Zuordnung von Hand): veröffentlicht oder archiviert nur Titel und Beschreibung (sonst
409 „erst zurückziehen“); jede andere Änderung setzt „geprüft“ auf „Entwurf“ zurück; bei Printful-Produkten Preise nur
über „Preise übernehmen“ und Varianten nur über „Farben und Größen“ (400). Kein Verkaufspreis unter dem Mindestpreis -
auch nicht 0 € (400), beim Anlegen wie beim Ändern; `place_order` nimmt ihn ebenfalls nicht. „Preise übernehmen“ lehnt
Selbstkosten unter dem Mindestpreis ab („Selbstkosten 15,00 € liegen unter dem Mindestpreis 20,00 € …“) und übernimmt
dann gar nichts.

**Nacheinander:** Jeder Schritt des Aufbaus hält eine kurze MongoDB-Sperre je Produkt
(`shop_catalog.product_lock`, `shop:product:<id>`, über alle Prozesse). Jede Admin-Änderung erhöht die `version` des
Produkts.

**Abgleich** (`shop_catalog_sync`): auf Knopfdruck („Mit Printful abgleichen“) und täglich um 05:20 Wiener Zeit
(Scheduler-Job `shop_catalog_sync`, alle nicht archivierten Produkte mit Printful-Produkt, ohne Schlüssel nichts).

- **Fail-closed:** gesperrt (`blocked_reason`) wird, was Printful nicht als „in stock“ meldet, wofür Printful gar
  nichts meldet („Lager bei Printful unbekannt.“), was nicht mehr im Katalog steht und wofür der Einkauf fehlt oder 0 €
  ist („Preis fehlt bei Printful.“), und deren Selbstkosten unter dem Mindestpreis liegen (ein veröffentlichtes
  Produkt verkauft nie still darunter weiter). Nur „in stock“ mit gültigem Preis hebt die Sperre auf. `place_order` prüft bei
  Printful-Produkten die Sperre **und** `in_stock is True` der Zuordnung.
- Preisänderung: neuer Einkauf an der Zuordnung plus `price_warning` (vorher/nachher, seit) - der Preis der Variante
  bleibt, bis die Finanzen übernehmen. Bestehende Bestellungen haben ihre Preise eingefroren.
- **Bruttoschätzung** (#2135): je Preisgruppe (gleicher Einkauf und gleiche Aufpreise laut Katalog, höchstens 20 je
  Produkt) eine Kostenschätzung - ein Stück nach Österreich (PLZ 1010) mit den Grunddateien der Variante; eine reine
  Platzhalter-Fläche (Gamertag, Nummer) nimmt für die Schätzung die Adresse einer anderen Grunddatei, für den Preis
  zählen nur Fläche und Technik. Gefragt wird ohne Sperre, gespeichert mit dem übrigen Ergebnis (`gross_estimate`).
  Die Preiswarnung vergleicht dann mit Printful brutto. Scheitert die Schätzung, bleibt die letzte - aber nur, solange
  sie zum Einkauf laut Katalog passt; sonst gilt bis zur nächsten Schätzung der Katalog netto („Schätzung veraltet“).
- Ausfall: nichts ändert sich; `catalog_sync` merkt Zeitpunkt, Ursache und `last_ok_at` - der Admin zeigt den letzten
  Stand mit Datum.
- **Kein alter Stand:** Printful wird ohne Sperre gefragt; geschrieben wird danach unter der Produkt-Sperre und nur,
  wenn die `version` des Produkts noch die gelesene ist. Sonst verwirft der Abgleich sein Ergebnis („Abgleich
  übersprungen: das Produkt wurde gerade geändert“, `catalog_sync.skipped`).
- **Einer zur Zeit:** Sperre `shop:catalog-sync` mit Ablauf (900 s, wird erneuert); ein zweiter Abgleich bekommt 409
  „läuft gerade“, der Tagesjob überspringt. Je angebotener Variante ein Preisaufruf, gemeinsames Rate-Limit (oben).
- **Alle Produkte:** der Tagesjob geht seitenweise (`PAGE_SIZE = 200`) über alle nicht archivierten Printful-Produkte.

| Route (alle `require_area("finance")`) | Zweck |
| --- | --- |
| `POST /api/admin/shop/products/{id}/printful` | Schritt 1: Printful-Produkt laden (`printful_product_id`) |
| `PUT /api/admin/shop/products/{id}/offer` | Schritt 2: Technik, Farben, Größen, eigene Farbbezeichnungen (`color_labels`, #2105) - danach Preise |
| `GET /api/admin/shop/printful-catalog` | Schritt 1: Produktsuche (`q`, `category_id`, `link`, `refresh`, #2069) |
| `PUT /api/admin/shop/products/{id}/layout` | Schritt 3: Druckflächen mit Motiv, Vorgabe, Größe und Platzhaltern, Fläche im Grundpreis (#2069) |
| `POST /api/admin/shop/products/{id}/layout/preview` | Schritt 3: Pläne für den ungespeicherten Aufbau (Fassung je Farbe, Bild, Rahmen) - speichert nichts; je Konto höchstens `SHOP_LAYOUT_PREVIEW_LIMIT` Aufrufe (Vorgabe 60) je `SHOP_LAYOUT_PREVIEW_WINDOW_SECONDS` (Vorgabe 60 s), darüber 429 (#2069) |
| `POST /api/admin/shop/products/{id}/print-files` | Schritt 3: Druckdateien erzeugen (#2069) |
| `POST /api/admin/shop/products/{id}/print-templates/refresh` | Druckvorlagen neu von Printful (#2069) |
| `GET /api/admin/shop/products/{id}/preview` | Vorschau einer Fläche je Farbe als PNG (#2069); je Konto gedrosselt wie die Vorschau des Aufbaus (eigener Zähler), darüber 429 (#1729) |
| `GET /api/admin/shop/products/{id}/print-files/{file_id}` | Grunddatei ansehen (#2069) |
| `POST /api/admin/shop/print-files/upload` | Fertige Druckdatei für Profis (#2069) |
| `GET`/`PUT /api/admin/shop/print-presets` | Positions-Vorgaben und Regeln (#2069); Seite „Vorgaben“ (#1708) |
| `GET /api/admin/shop/products/{id}/versions` | Version vergleichen (#1707): frühere Fassungen und die Änderungen gegenüber der aktuellen (`against` wählt die Fassung, Vorgabe die letzte) |
| `GET /api/admin/shop/print-templates/{printful_product_id}/images/{index}` | Vorlagenbild über die Website (#2069), mit `tint=rrggbb` in der Shirtfarbe eingefärbt (#2105, nur Farbcodes aus den Printful-Daten) |
| `GET /api/admin/shop/products/{id}/name-sample` | Beispielname einer Namensebene in echter Größe als PNG (`kind`, `color`, `text_height_cm`, `max_width_cm`, #2105) |
| `POST /api/admin/shop/products/{id}/prices/estimate` | Schritt 4: Brutto bei Printful schätzen (#2135) - ändert keinen Preis; je Konto höchstens 10 Aufrufe je Minute, darüber 429 |
| `POST /api/admin/shop/products/{id}/prices/accept` | Schritt 4: Printful brutto (ohne Schätzung den Katalog netto) als Mitgliederpreis übernehmen |
| `POST /api/admin/shop/products/{id}/sync` | Mit Printful abgleichen (Person im Protokoll) |
| `POST /api/admin/shop/products/{id}/status` | Schritt 5: `reviewed`, `active` (Grund Pflicht), `draft`, `archived` |

**Version vergleichen (#1707).** Jede Änderung am Aufbau - Schritt 1 bis 3 und der Stand (`shop_catalog.save_setup`) -
und jede übernommene Preisänderung (`accept_prices`) legt den Stand **davor** in `shop_product_versions` ab: gelesen vor
dem Schreiben, abgelegt erst nach Erfolg (ein 409 hinterlässt nichts), ein unverändertes Speichern legt nichts ab. Unter
den Schritten zeigt „Version vergleichen“ eine frühere Fassung gegen die aktuelle, gruppiert nach Flächen (neu,
entfernt, Art, Fläche im Grundpreis, Untergrund), Ebenen und Motiven (Motiv, Ausnahme je Farbe, Vorgabe, Breite,
Versatz, Textgrößen, Schrift, Farbe, Fassung), Angebot (Printful-Produkt, Technik, Farben, Größen), Preisen und Stand -
als Sätze vom Server (`services/shop_product_versions.py`, rein: `compare`). Bestellungen hängen nicht daran: sie
frieren Druckdateien und Motiv-Fassungen selbst ein. Tests: `backend/tests/test_shop_product_versions_unit.py`.

Mockups und ihre Prüfung seit #1710 (Abschnitt unten). Offen für spätere Pakete: eigene Fotos, Galerie im Admin und
Größentabelle. Löwe und Gamertag sind
seit #2069 **eine** Datei je Fläche, seit #2150 auch mit der Vereinsnummer - der Testentwurf (#2062) schickt genau sie.

### Produktoptionen von Printful (#2158)

Code: `backend/services/shop_options.py`, Adapter `printful_client.product_options` und `_line_payload`. Zuschnitt- und
Nahtprodukte (cut & sew, etwa das Allover-Trikot) verlangen je Position **Produktoptionen** - ohne Nahtfarbe lehnt Printful
schon die Kostenschätzung ab („The required product option: `stitch_color` is missing.“).

- **Katalog:** Schritt 1 („Printful-Produkt laden“, `GET /v2/catalog-products/{id}`) liest `product_options` zeilenweise
  (Printful `CatalogOption`: `name`, `techniques`, `type`, `values`) und speichert sie im Abzug (`printful.options`). Eine
  unlesbare Zeile wird mit kurzem Grund übersprungen (`printful.options_skipped`, ohne Werte). Produkte, die vor #2158
  geladen wurden, zeigen „Produktoptionen noch nicht geladen“ (gelb) - einmal Schritt 1 neu laden.
- **Pflicht:** Printful sagt im Katalog nicht, welche Option Pflicht ist. Pflicht sind die Optionen in
  `shop_options.REQUIRED` - bisher die Nahtfarbe `stitch_color` (aus der Fehlermeldung von Printful); weitere kommen dazu,
  sobald Printful sie verlangt. Sie gehen immer mit, unabhängig von der Technik. Andere Optionen (etwa Innentasche) zeigt
  Schritt 2 nur als Hinweis - sie werden nicht gesendet, es gilt die Vorgabe von Printful.
- **Katalog ohne Nahtfarbe:** Der Katalog nennt die Pflichtoption nicht immer - das Allover-Trikot (Katalogprodukt 644)
  liefert nur `notes`, die Schätzung verlangt trotzdem `stitch_color`. Für Zuschnitt und Naht (`cut-sew`) gilt dann die
  Vorgabe `shop_options.FALLBACK` (`white` / `black`, wie in der Printful-Doku). Schritt 2 zeigt die Auswahl, ohne Wahl
  ist die Position nicht bestellbar. Nach dem Deploy: Schritt 2 einmal speichern („Speichern und Preise laden“).
- **Schritt 2:** je Pflichtoption eine Auswahl mit deutscher Bezeichnung („Nahtfarbe: Weiß / Schwarz“), Vorgabe der
  erste erlaubte Wert. Gespeichert am Angebot (`offer.options`, Protokoll `shop.product.offer`); nur Werte aus dem
  Katalog (`PUT …/offer` mit `product_options`). Fehlt eine Pflichtoption, ist der Prüfpunkt **Produktoptionen von
  Printful** rot, und die Position ist nicht bestellbar.
- **Senden:** `product_options: [{name, value}]` je Position in Kostenschätzung, Testentwurf und Auftrag
  (`DraftLine.options`). Produkte ohne Pflichtoptionen senden das Feld nicht - ihr Rumpf bleibt unverändert.
- **Bestellung:** `place_order` friert die Optionen je Position ein (`shop_order_items.product_options` mit Bezeichnung)
  - eine spätere Änderung in Schritt 2 wirkt nicht zurück.
- **Testentwurf:** die Vorschau nennt die Optionen; der Abgleich nach dem Senden vergleicht sie mit der Antwort von
  Printful (Zeile „Produktoptionen“, falsch übernommen ist rot).
- **Vertrag:** `tests/contracts/printful/openapi-v2-excerpt.json` (`CatalogOption`, `ProductOption`), Fake mit
  `set_product_options(…, required=…)` - ohne Pflichtoption antwortet er wie Printful mit 400. Tests:
  `backend/tests/test_shop_product_options_unit.py`, Vitest der Seiten, `frontend/e2e/shop-product-options.spec.js`.

## Druckvorlagen und Druckdateien (#2069)

Code: `backend/services/shop_print_templates.py` (Vorlagen von Printful, Vorlagenbilder, Positions-Vorgaben),
`shop_print_files.py` (Motive, Generator, Ablage, Bestellung, Umstellung), `shop_catalog_search.py` (Produktsuche),
Routen `backend/routes/shop_print_template_routes.py` und `shop_product_routes.py`, Seite
`frontend/src/pages/admin/ShopLayoutStep.jsx` (Schritt 3) und `ShopProductSearch.jsx` (Schritt 1), Vorschau-Rechnung
`frontend/src/lib/shopLayout.js` (Spiegel der Server-Rechnung). Ziel: Druckdateien passen **zu 100 % zu Printful** - für
jedes Produkt, auch neue -, ohne eigenes Grafikprogramm.

**Eine Printful-Druckdatei ist immer die ganze Fläche einer Platzierung** in exakter Pixelgröße; das Motiv liegt darin,
der Rest ist transparent. Abgeglichen mit den offiziellen Vorlagen (Maße in `manifest.json`, „print_templates“):

| Produkt | Fläche | Druckdatei |
| --- | --- | --- |
| T-Shirt Gildan 5000 (DTG/DTF) | vorne bzw. hinten | 1800 × 2400 px bei 150 DPI = 30,48 × 40,64 cm |
| Gildan 5000 | Ärmel / Innenetikett | 600 × 525 bzw. 450 × 450 px bei 150 DPI |
| Trikot Allover | vorne bzw. hinten / Ärmel | 4950 × 6750 bzw. 4950 × 2250 px bei 150 DPI |
| Snapback (DTF) | vorne | 1350 × 705 px bei 300 DPI - die Produktseite nennt 13,97 × 6,35 cm, die API gilt |
| Tasse | 11 oz / 15 oz | 2250 × 925 bzw. 2253 × 1084 px bei 300 DPI (je Größe eine eigene Fläche) |
| Badetuch | 30×60 / 36×72 | 9300 × 4800 bzw. 11100 × 5700 px bei 150 DPI |

### Vorlagen von Printful

- **Maße:** `GET /v2/catalog-products/{id}/mockup-styles` - je Platzierung und Technik Druckbereich in Zoll und DPI;
  Druckdatei = `round(Zoll × DPI)` Pixel. Sind alle Ansichten einer Zeile auf Varianten beschränkt
  (`restricted_to_variants`), gilt die Fläche nur für diese - so bekommt die 15-oz-Tasse ihre eigene Datei (Gruppe).
- **Vorlagenbild:** `GET /v2/catalog-products/{id}/mockup-templates` - halbdurchsichtiges Bild mit Sicherheitslinien
  und die Lage des Druckbereichs darin (Pixel des Bilds), dazu `overlay` oder `background`.
- Gespeichert in `shop_print_templates` (eine Zeile je Printful-Produkt). Geholt in Schritt 1, bei „Mit Printful
  abgleichen“, im täglichen Abgleich und mit „Vorlagen neu laden“. Die Prüfsumme (`hash`) deckt nur die Maße ab. Ändert
  Printful eine Fläche, stehen die Sätze in `changes` und im Protokoll (`shop.print_template.change`), und alle Dateien
  dieser Fläche gelten als **veraltet**. Scheitert Printful, bleibt der letzte Stand (`last_error`).
- **Zeilenweise gelesen (#2091):** Eine Zeile, die nicht passt, wird übersprungen statt die ganze Antwort zu verwerfen.
  Der Grund nennt nur Platzierung und Technik (wenn lesbar), Feldname und erwarteten Typ - **keine Werte, keine
  Adressen** - und steht unter „übersprungen“ (`skipped`, gleiche Gründe zusammengefasst) und einmal je Abruf im Log.
  Großzügig, wo es sicher ist: Zahlen als int, float oder Zahl-Text, Pixel gerundet; DPI muss eine ganze Zahl von 72
  bis 1200 sein. Vorlagenbilder mit `role` `extra`/`advanced_template` (oder `template_type` `advanced`) werden still
  ausgelassen, `template`/`primary` für die Vorschau bevorzugt. Ein fehlendes oder nicht-https Vorlagenbild kostet nur
  die Vorschau dieser Zeile (ein schlechter Hintergrund nur den Hintergrund); sind die Vorlagenbilder gar nicht
  abrufbar (außer vorübergehend), bleiben die Druckflächen wählbar - mit den bisher gespeicherten Vorlagenbildern,
  sonst Vorschau ohne Bild mit Hinweis. Nur wenn mockup-styles **keine einzige** brauchbare Zeile liefert, scheitert
  der Abruf (`no_usable_rows`) mit dem häufigsten Grund in der Meldung.
- **Nie halb übernehmen (#2091):** Fehlt zu einer Platzierung und Technik eine übersprungene Zeile, gelten für genau
  dieses Paar die Einträge des gespeicherten Stands weiter - kein „Entfällt“, kein Hin und Her im Protokoll, Prüfsumme
  stabil. Ohne gespeicherten Stand fehlt das Paar ganz, bis Printful es vollständig liefert - eine fehlende Gruppe
  (etwa die 15-oz-Tasse) fällt nie auf die allgemeine Fläche. Ist Platzierung oder Technik einer übersprungenen Zeile
  nicht lesbar, werden keine neuen Maße übernommen (`last_error`, `skipped`, alter Stand bleibt).
  Übernommene Paare stehen mit Datum in `carried` (`carried_since`, das erste Datum bleibt; eine vollständige Antwort
  leert die Liste). Solange eines übernommen ist, warnt die Prüfung „Druckvorlage“ (gelb) und der Abgleich meldet eine
  Warnung statt „ok“ (`catalog_sync.warning`, `sync_all` zählt `warnings`); nach `TEMPLATE_MAX_AGE_DAYS` (14 Tage)
  wird die Prüfung rot wie bei einer veralteten Vorlage.
- **Zu große Flächen** (über `MAX_FILE_PIXELS`) sind gültige Zeilen: das ganze Paar fällt weg und wird **nie** aus dem
  alten Stand übernommen - „Entfällt“ im Protokoll, betroffene Varianten gesperrt, statt Druckdateien in falscher Größe.
- Ein Sicherheitsbereich als Zahl steht nicht in v2 (er ist ins Vorlagenbild gezeichnet) - dafür gibt es einen
  einstellbaren **Sicherheitsrand** je Art der Fläche (Vorgabe 0 cm).
- **Vorlagenbilder über die Website:** `GET /api/admin/shop/print-templates/{printful_product_id}/images/{index}` holt
  nur Adressen aus der gespeicherten Vorlage, nur von festen Printful-Hosts (`IMAGE_HOSTS`, https, Port 443, ohne
  Anmeldedaten), ohne Weiterleitung, höchstens 8 MB und 30 Millionen Pixel, neu kodiert als PNG ohne Metadaten,
  zwischengespeichert unter `UPLOAD_DIR/shop-templates/`. Eine Adresse aus der Anfrage gibt es nicht - keine offene
  Weiterleitung.
- **Flächennamen deutsch (#2105):** `placement_label` übersetzt jede Printful-Platzierung - bekannte Kennungen aus der
  Liste, sonst wortweise aus Kennung bzw. Anzeigename (Vorderseite, Rückseite, Ärmel links/rechts mit „(kurz)“/„(lang)“,
  Innen-/Außenetikett, Brust, Tasche, Kapuze, Nacken, groß, Stickerei …; Füllwörter wie „print“ und die Technik fallen
  weg). Englisch nur als letzter Rückfall - Schritt 3 zeigt dann „Bezeichnung von Printful (englisch)“. Gespeicherte
  Vorlagen werden beim Lesen (`get`) übersetzt, ohne Datenänderung. Techniken stehen in Meldungen deutsch
  (`TECHNIQUE_LABELS`, wie `shopTechniques.js`).
- **Vorschau in der Shirtfarbe (#2105):** je Fläche und angebotener Farbe das Vorlagenbild, dessen `variant_ids` eine
  Variante dieser Farbe enthalten (`preview_for_color`, ausgeliefert als `preview_by_color`; bei gleicher Rolle das
  farbspezifische). Gilt das gewählte Bild nur für Varianten dieser einen Farbe, wird es so gezeigt. Gilt es für
  mehrere Farben oder keine, färbt der Server es ein (`tint`, Bild-Adresse mit `?tint=rrggbb`): Hintergrund ist, was
  vom Bildrand her zusammenhängt - bei überwiegend durchsichtigem Rand die Durchsicht, sonst die Randfarbe (Median) mit
  einer Toleranz aus dem Rauschen des Rands (höchstens 24); fließt er in die Mitte des Druckbereichs (helles Shirt,
  Lücke in der Kontur), noch einmal mit halber Toleranz. Die Kleidung bekommt den Farbcode, multipliziert mit ihrer
  Schattierung (Helligkeit je Pixel durch die mittlere Helligkeit der Kleidung) - Falten bleiben, Schwarz bleibt
  schwarz; Ränder weich übergeblendet. Ein deckender Hintergrund bleibt unverändert; hinter einem Ghost-PNG kommt außen
  ein ruhiges Hellgrau, ein Loch für den Druckbereich bleibt durchsichtig. Unter 5 % Kleidung (nur Hilfslinien) bleibt
  das Bild, wie es ist. Nur Farbcodes aus den gespeicherten Printful-Daten eines Produkts mit diesem Printful-Produkt
  (`allowed_tints`), sonst 404; zwischengespeichert je Bild und Farbe (Name aus der Prüfsumme, `TINT_VERSION`), höchstens
  1200 px Kantenlänge. Dasselbe gilt für die Vorschau-PNG je Farbe.

### Positions-Vorgaben (einstellbar)

Dokument `settings` mit `id = "shop_print_presets"` (Finanzen, Grund optional, Protokoll `shop.print.presets` mit
hinzugefügt/entfernt/geändert und den Regeln vorher/nachher). Jede Vorgabe ist **relativ zur Fläche**: waagrechte Mitte
als Anteil der Breite, Anker oben/mittig/unten, Abstand oben in cm, Standardbreite in cm - und gilt für Arten von
Flächen (Vorderseite, Rückseite, Ärmel, Etikett, Sonstige). Eine Vorgabe ist eine Empfehlung: sie bleibt in der Fläche
(und im Sicherheitsrand); danach kommt die Feinjustierung als Versatz in cm.

| Vorgabe | Fläche | Mitte / Anker / oben / Breite |
| --- | --- | --- |
| Brust rechts (vom Träger aus) - von vorne gesehen links, hier sitzt der Löwe | vorne | 27 % / oben / 5 cm / 8,9 cm |
| Brust links (vom Träger aus) | vorne | 73 % / oben / 5 cm / 8,9 cm |
| Vorne mittig, Vorne groß | vorne | 50 % / oben / 7,5 bzw. 2,5 cm / 20 bzw. 28 cm |
| Rücken groß, Rücken oben, Nacken | hinten | 50 % / oben / 5, 2,5, 0 cm / 28, 12, 7 cm |
| Ärmel, Etikett | Ärmel, Etikett | 50 % / mittig / 7,5 bzw. 6 cm |
| Kappe vorne | vorne | 50 % / mittig / 10 cm |
| Tasse umlaufend, Tasse einseitig, Tuch mittig | sonstige | 50 % bzw. 25 % / mittig / ganze Fläche, 8 cm, 40 cm |
| Brust gegenüber dem Motiv (Name) | vorne | gespiegelt zum ersten Motiv, senkrechte Mitte des Namens auf dessen Mitte |
| Unter dem Motiv, Rücken oben (Name), Mittig (Name) | alle bzw. hinten | unter dem ersten Motiv (1 cm Abstand), oben 3 cm, mittig |
| Trikot Rücken: Name oben, Vereinsname unten (#2142) | hinten | 50 % / oben 8 cm bzw. unten 8 cm |
| Trikot Rücken: Nummer darunter (#2142) | hinten | unter der Ebene davor, 2 cm Abstand (`follow = "stack"`) |

Abstand oben bzw. unten zählt bis zum Rahmen der Leinwand (bei Namen mit Luft für Akzente und Unterlängen). Der Bezug
**„unter der Ebene davor“** (`stack`, #2142) misst dagegen an den sichtbaren Kanten: von der Grundlinie der Ebene davor
(bei einem Motiv dessen Unterkante) bis zur Oberkante der Großbuchstaben bzw. Ziffern - „Ebene davor“ ist die zuletzt
gesetzte (Motive zuerst, dann die Textebenen in ihrer Reihenfolge).

**Vorlagen mit mehreren Ebenen** (#2142, `sets` im selben Dokument, `MAX_SETS` 20): je Vorlage Kennung, Bezeichnung,
Hinweis, Arten der Fläche und bis zu sechs Ebenen mit Art (`motif`, `gamertag`, `member_number`, `text`),
Positions-Vorgabe (passend zur Art und allen Flächen der Vorlage) und - wenn gewünscht - Breite, Texthöhe, Höchstbreite,
Schrift, Kontur und festem Text. Eine Vorlage, deren Vorgabe es nicht mehr gibt, fällt beim Lesen weg (Log);
beim Speichern wird sie abgelehnt. Vorgabe:

| Vorlage | Fläche | Ebenen |
| --- | --- | --- |
| Trikot Rücken | hinten | Gamertag „Name oben“ 7 cm (verkleinert bis 2,4 cm, bis 45 cm breit), Vereinsnummer „Nummer darunter“ 20 cm (bis 10 cm, 40 cm breit), fester Text „Vereinsname unten“ 3,5 cm (bis 1,75 cm, 45 cm breit, „THE LION SQUAD“) - Sportschrift |
| Trikot Brust | vorne | Motiv „Brust rechts (vom Träger aus)“, Vereinsnummer „gegenüber“ 6 cm (bis 3 cm, 12 cm breit), Sportschrift |

Die Größen passen zum Allover-Trikot (83,8 × 114,3 cm): „GAMERTAG“ steht in voller Höhe, 16 × „W“ und jede
vierstellige Wunschnummer passen bis zur Mindesthöhe (Tests rendern das echt). Auf einer kleineren Fläche kürzt
Schritt 3 Höchstbreite und Texthöhe der Vorlage auf die Fläche; danach die Größen prüfen - die Vorschau zeigt rot, was
hinausragt. Neue Vorlagen kommen wie neue Vorgaben auch zu einer gespeicherten Liste dazu (`known_default_sets`), eine
bewusst entfernte bleibt weg; falsche Typen in `sets` lehnt die Route mit 400 ab. Gamertag und Vereinsnummer kommen nur mit passender
Personalisierung dazu (sonst sagt Schritt 3, was ausgelassen ist). Kommt mit einer neuen Fassung eine neue Vorgabe dazu,
erscheint sie auch in einer schon gespeicherten Liste - außer, sie war schon bekannt und wurde bewusst entfernt
(`known_defaults` am Dokument).

**Seite „Vorgaben“ (#1708)** unter Verwaltung → Finanzen → Shop → Vorgaben (`/admin/shop/vorgaben`): je Vorgabe
Bezeichnung, Hinweis, Arten der Fläche, waagrechte Mitte in %, Anker, Abstand und Standardbreite in cm (mit Zoll), bei
Namen der Bezug (gegenüber, unter dem Motiv, unter der Ebene davor) mit Abstand; eine kleine Skizze zeigt die Lage auf
einer Shirt-Vorderseite (12 × 16 Zoll). Neue Vorgaben bekommen eine freie Kennung (`eigene_motiv_1` …), bestehende
behalten ihre (Produkte merken sie sich); „Auf Standard“ holt die Werksvorgabe. Entfernt man eine Vorgabe, die eine
Vorlage mit mehreren Ebenen benutzt, sagt die Seite vor dem Speichern, welche Vorlage wegfällt. Darunter die Regeln
(Sicherheitsrand je Fläche, Mindest-Auflösung und Warnschwelle in % der Vorlage mit dem Wert bei 150 DPI, kleinste
Breite). Dieselben Grenzen wie der Server stehen gleich am Feld (`frontend/src/lib/shopPresets.js`); gespeichert wird
nur, was sich geändert hat (Vorgaben bzw. Regeln), mit optionalem Grund ins Protokoll. Die Vorlagen selbst stehen dort nur
zum Lesen - geändert werden sie weiter über die Route.

**Regeln** im selben Dokument: Sicherheitsrand je Art der Fläche (cm), Auflösung eines Rastermotivs als Anteil der DPI
der Vorlage (darunter abgelehnt: Vorgabe 0,66 - also unter 100 DPI bei 150; darunter gewarnt: Vorgabe 1,0) und die
kleinste Breite eines Motivs (Vorgabe 1 cm). Routen: `GET`/`PUT /api/admin/shop/print-presets` (`presets`, `rules`,
`sets`; die Antwort nennt dazu `defaults` und `default_sets`).

### Aufbau je Produkt (Schritt 3)

`product.placements` je Printful-Fläche: `key` (= Printful-Platzierung), `technique`, `mode` (`layout` - Motiv und
Position; `upload` - fertige Druckdatei als Hintergrund, Abschnitt [Allover](#allover-hintergrund-mit-ebenen-2141)) und
`layers` - bis zu sechs je Fläche (`MAX_LAYERS`), auch mehrere Motive. Jede Ebene darf eine **Fassung von Hand**
haben (`variant`: `light` oder `dark`, #2141); ohne Angabe entscheidet der Untergrund (Abschnitt Allover). Die Arten:

- `motif`: Vorgabe, Breite in cm (der Regler endet an der Fläche), Versatz in cm, Motiv (`motif.key`) und - nur wenn
  nötig - eine **Ausnahme je Farbe** (`motif.by_color`: für diese Farbe ein anderes Motiv). Sonst gilt je Shirtfarbe
  automatisch die passende Fassung des Motivs (Abschnitt „Motive“: Hauptdatei für dunkle, Fassung für helle Shirts nach
  dem Farbwert von Printful; eine Ausnahme am Motiv geht vor).
- `gamertag`, `member_number`: Platzhalter mit Vorgabe (etwa „Brust gegenüber dem Motiv“); ihre Datei entsteht je
  Bestellung. Höchstens einer je Fläche, nur mit passender Personalisierung. Die Größe ist die Leinwand der
  Gamertag-Datei (`shop_gamertag.canvas`), ihr Anker (`anchor_y_in`) liegt auf der halben Höhe. **Je Ebene
  einstellbar (#2105):** `text_height_cm` (Texthöhe), `max_width_cm` (Höchstbreite der Leinwand) und seit #2142
  `min_text_height_cm` (bis dahin wird ein zu breiter Name verkleinert; ohne Angabe im Verhältnis der Gamertag-Regeln);
  ohne Angabe die globalen Gamertag-Regeln. **Seit #2142 begrenzt die Fläche** statt fester 2 bzw. 12 Zoll: Höchstbreite bis zur Breite
  der Fläche ohne Sicherheitsrand, Texthöhe so, dass die Leinwand samt Kontur in deren Höhe passt (`shop_products._text_bounds`,
  in Schritt 3 `textBoundsCm`); die Meldung nennt die Grenze in cm („so viel lässt die Fläche „Rückseite“ mit
  Sicherheitsrand zu“), und ragt der Rahmen samt Versatz hinaus, lehnt die Prüfung ab. Untergrenzen 0,25 bzw. 1,27 cm;
  ohne Fläche nur die technische Grenze (200 cm, höchstens 20 Millionen Pixel je Leinwand bei der DPI der Regeln). Die globalen
  Gamertag-Regeln bleiben Vorgabe mit ihren Grenzen. Dazu je Ebene **Schrift** (`font`, eine der freigegebenen) und
  **Kontur** (`outline_cm` 0,05 bis 2 cm, `outline_ink` fest oder automatisch die Farbe mit dem höchsten Kontrast zur
  Schrift). `shop_gamertag.layer_rules` macht daraus die Regeln der Ebene (die Mindesthöhe der Verkleinerung bleibt
  im selben Verhältnis; die Kontur zählt nur gesetzt zum `rules_hash`) - Platzieren (`text_canvas_px`), die
  Bestelldatei (`shop_gamertag.store(…, layer=…)`, `rules_hash` der Ebene) und die Vorschau lesen dieselben Werte. Die
  Grunddateien enthalten keinen Namen und werden davon nicht „veraltet“. In der Vorschau steht ein **Beispielname in
  echter Texthöhe** (`GET …/products/{id}/name-sample`, gerendert wie die Druckdatei: `GAMERTAG` bzw. die höchste
  Wunschnummer, Vorgabe `99`; Farbe wie bei der Bestellung, mit Schrift und Kontur); die Leinwand bleibt nur ein feiner
  Rahmen. Der Beispielname kommt in **Vorschau-Auflösung** (100 DPI, Maße in Zoll gleich), mit `placement` gilt die
  Grenze der Fläche wie beim Speichern; je Konto gedrosselt (`SHOP_NAME_SAMPLE_LIMIT`, Vorgabe 120 je
  `SHOP_NAME_SAMPLE_WINDOW_SECONDS` = 60, darüber 429). Alle Text-Renderings - Bestelldatei, Grunddatei, Beispiel,
  Vorschau-PNG - laufen in einem Thread und teilen sich zwei Plätze je Prozess (`shop_gamertag.render_async`, wie
  `shop_motifs.pair_semaphore`; ein Beispiel wartet höchstens 20 s, dann 429). Die **Vereinsnummer** (#2142) hat nur
  Ziffern (höchstens vier wie die Wunschnummer) und eine Leinwand so hoch wie die Ziffern - ohne Platz für Akzente und
  Unterlängen; ihre Texthöhe misst die Ziffern.
- **Breitester Text beim Speichern (#2142):** Hat eine Vereinsnummer-Ebene eigene Werte, muss die höchste Wunschnummer
  (so viele Stellen wie die Einstellung „bis“, mit der breitesten Ziffer der Schrift) bis zur Mindesthöhe in die
  Höchstbreite passen, ein fester Text mit seinem Text - sonst lehnt das Speichern mit Begründung ab. Beim Gamertag
  (16 × „W“ in Höchstlänge der Gamertag-Regeln) ist es nur ein Hinweis an der Ebene (`layer_hints`): 16 × „W“ brauchen
  schon bei 0,8 cm Texthöhe rund 16 cm, jedes Namensfeld auf der Brust wäre sonst unspeicherbar - einen zu langen
  Namen lehnt die Bestellung ohnehin mit Begründung ab. Eine Konturfarbe oder Schrift, die es nicht mehr gibt, lehnt
  das Speichern ab; beim Rendern gilt dafür wieder automatisch bzw. die Schrift der Regeln.
- `text` (**Fester Text**, #2142), etwa der Vereinsname: `text` (bis 40 Zeichen: Buchstaben A–Z, Ziffern, Umlaute, ß und
  `. , - _ & ' ! ? : / # + ( )` - eine eigene feste Liste, unabhängig von den Gamertag-Regeln; keine Emojis), Vorgabe, Texthöhe, Höchstbreite, Schrift, Farbe
  (`ink` fest oder automatisch nach Untergrund wie bei den Namen, #2141) und Kontur. Mehrere je Fläche, ohne
  Personalisierung. Er ist für alle Bestellungen gleich und liegt darum **in der Grunddatei** (`BASE_KINDS`):
  `_render_base` rendert ihn wie einen Namen (`shop_gamertag.render(…, kind="text")`) in seinen Rahmen. Der
  `layout_hash` bekommt dafür einen Eintrag `texts` (Rahmen, Text, Farbe samt Farbwert, `rules_hash`, Konturfarbe) - nur,
  wenn es einen festen Text gibt: ein geänderter Text, eine andere Größe, Schrift oder Farbe macht die Grunddatei
  „veraltet“, bestehende Produkte ohne festen Text behalten ihren Fingerabdruck.

Die Reihenfolge der Ebenen: Motive zuerst (ein Name folgt dem ersten Motiv), danach die Textebenen in ihrer Reihenfolge
- so bleibt bei „Trikot Rücken“ der Name vor der Nummer.

**Ausrichten (#2142):** je Ebene „Mittig auf Fläche“ (setzt den Versatz waagrecht) und „Abstand zur Ebene darüber“ in
cm (die Ebene, deren sichtbare Unterkante am nächsten darüber liegt; setzt den Versatz senkrecht, gemessen wie bei
„unter der Ebene davor“).

**Präzise setzen (#2117):** Alles ändert nur den Versatz (`offset_x_cm`/`offset_y_cm`) - die Vorgabe bleibt verknüpft,
„Auf die Vorgabe“ setzt den Versatz auf 0. Lage = Vorgabe + Versatz, darum lässt sich jede Lage als Versatz ausdrücken;
`place_motif`/`place_text` und die Druckdatei bleiben unverändert (gleicher Versatz = byte-gleiche Datei). Der Browser
rundet den Versatz jetzt auf 0,01 cm wie der Server (vorher 0,1 cm) - alte Produkte laden unverändert.
- **Position als Zahl** je Ebene: „Von oben“ (sichtbare Oberkante, bei Text die Großbuchstaben bzw. Ziffern) und
  waagrecht „Von der Mitte“ (minus = links, von vorne gesehen) oder „Vom linken Rand“. Komma oder Punkt, − und + bzw.
  Pfeiltasten im Feld je 0,1 cm, mit Umschalt 1 cm. Begrenzt so, dass der Versatz höchstens ±`max_offset_cm`
  (300 cm) beträgt - jede Änderung wird dort begrenzt statt erst beim Speichern abgelehnt. Bei Textebenen misst „Vom
  linken Rand“ den Rahmen der Höchstbreite (der Name steht mittig darin); ein Hinweis sagt das.
- **Ausrichten mit einem Klick:** „Mittig auf Fläche“, „Zur Gegenseite spiegeln“ (an der Flächenmitte) und „Ausrichten
  an“ einer anderen Ebene: gleiche Höhe (senkrechte Mitten), gleiche Oberkante, gleiche Mitte waagrecht, gegenüber
  (gespiegelt, auf gleicher Höhe). Ebenen, die der gewählten folgen (etwa der Name „gegenüber dem Motiv“), stehen nicht
  zur Wahl - sie wandern mit.
- **Ziehen mit Einrasten:** an Mittellinien, Rändern, Sicherheitsrand und Kanten bzw. Mitten anderer Ebenen (6
  Bildschirm-Pixel, beim Zoom also feiner), mit Hilfslinie; sonst landet die angezeigte Position auf dem Raster
  (Vorgabe 0,5 cm; einstellbar ohne, 0,1, 0,25, 0,5, 1 oder 2 cm). Eine Achse, die sich kaum bewegt (unter der
  Ziehschwelle von 3 px) oder weniger als einen Rasterschritt ohne Hilfslinie, bleibt genau stehen - waagrechtes
  Ziehen lässt ein gesetztes „Von oben“ wie 5,13 cm unverändert. Frei ziehen: Alt oder Strg gedrückt, oder
  „Einrasten (Hilfslinien und Raster)“ aus (dann ist auch die Raster-Auswahl ausgegraut). Während des Ziehens fängt
  die Seite die Alt-Taste ab (Firefox öffnete sonst die Menüleiste). Beim Ziehen zeigt eine Live-Anzeige die Position in cm. Raster, Einrasten und Messart merkt sich der Browser
  (`tls_shop_place_v1`).
- **„Groß bearbeiten“:** nur die Druckfläche, fast bildschirmfüllend; Zoom 100 bis 800 % per Mausrad (an der Maus;
  gesammelt: ein Schritt je Raste, höchstens alle 100 ms - ein Trackpad springt nicht auf 800 %), + und − oder
  „Einpassen“, verschieben mit Umschalt + Mausrad oder Ziehen auf freier Fläche. Je stärker der Zoom, desto
  feiner das Ziehen. Unten die Zahlen der gewählten Ebene.
- **Größe am Griff (#1708):** an der gewählten Motivebene sitzt unten rechts ein Griff (groß genug für den Finger) -
  Ziehen skaliert proportional um die Mitte der Ebene (die Breite wächst um die doppelte waagrechte Bewegung, die
  Höhe folgt dem Motiv), auf 0,1 cm, begrenzt auf die kleinste Breite der Regeln und die Fläche. Mit der Tastatur auf
  der Ebene `+` und `−` (0,1 cm, mit Umschalt 1 cm). Beim Ziehen zeigt die Live-Anzeige Breite × Höhe in cm und Zoll
  und die DPI.
- **Maße und DPI live (#1708):** unter der Breite jeder Motivebene Breite × Höhe in cm und Zoll und die Auflösung mit
  derselben Schwelle wie der Server (unter `min_dpi_ratio` × DPI der Vorlage „zu wenig“ samt größter scharfer Breite,
  unter `warn_dpi_ratio` „knapp“, sonst „gut“; ein SVG ist „Vektor - scharf in jeder Größe“). Zählt die niedrigste der
  Motive, die diese Ebene je Farbe druckt (Hauptmotiv und Ausnahmen). Prüfen und ablehnen tut weiter der Server beim
  Erzeugen.
- **Handy:** Ziehen per Finger geht, Hauptweg sind die Zahlen; kein seitliches Scrollen bei 390 px. Die Bedienhilfe
  nennt dort weder Alt noch Pfeiltasten.
Die Rechnungen stehen rein in `frontend/src/lib/shopPlacement.js` (Tests in `shopPlacement.test.js`; seit #1708 auch
`scaledWidth`, `motifDpi`, `dpiState`, `sharpWidthCm`).

**Tests aus #1708** (Ergänzung 15.10.2026) über den Weg der Produktverwaltung in
`backend/tests/test_shop_1708_acceptance_unit.py`: verschobene Ebene (neue Datei, Motiv um genau den Versatz versetzt,
andere Fläche unberührt), zu niedrige Auflösung (abgelehnt, keine Datei, nicht prüfbar), fehlende Farbvariante (Prüfung
nennt Fläche und Farbe, keine Bestellung), Druckflächenverletzung (abgelehnt mit cm und Zoll, nichts gespeichert),
weißes Logo auf Schwarz und dunkles auf Weiß, und eine alte Bestellung behält Dateien und Motiv-Fassungen nach neuem
Motiv und neuem Aufbau. Ob Printful die Dateien als gültig annimmt, zeigt erst das echte Konto (#1700).

**Fassung und Farbe bei Textebenen (#2142):** Bei Gamertag, Vereinsnummer und festem Text steuert der Untergrund nur die
Farbe - Schritt 3 zeigt dort darum nur „Farbe: Vereinsblau (aus Hintergrund)“ bzw. „(nach der Shirtfarbe)“, die Wahl
„Fassung“ bleibt den Motiven (eine früher gesetzte bleibt zum Zurücksetzen sichtbar). Liegt ein Hintergrund in der
Vorschau, der nicht mehr zur Vorlage passt (`background_ok` falsch, etwa nach einer Änderung bei Printful), entscheidet
er nicht - die Vorschau sagt das unter dem Bild, bis er neu hochgeladen ist.

`PUT /api/admin/shop/products/{id}/layout` prüft für **jede angebotene Farbe und jede Größe mit eigener Fläche**, dass
alles ganz in der Fläche liegt - sonst 400 mit px, cm und Zoll. Protokoll `shop.product.layout` mit vorher/nachher.

**Umstellung alter Produkte** (feste Zoll-Positionen aus #1707): beim Lesen rechnet die Website sie um (nächste Vorgabe
nach der waagrechten Mitte, Breite in cm, der Rest als Versatz - die Lage bleibt). Gespeichert wird beim nächsten
Speichern in Schritt 3 oder mit dem Werkzeug:

```bash
docker compose exec backend python scripts/shop_print_layout.py                       # Trockenlauf: was würde
docker compose exec backend python scripts/shop_print_layout.py --anwenden            # speichern, alte Platzierungen in placements_legacy, Dateien erzeugen
docker compose exec backend python scripts/shop_print_layout.py --abbauen             # Rückweg ansehen
docker compose exec backend python scripts/shop_print_layout.py --abbauen --anwenden  # alte Platzierungen wieder einsetzen
```

Ein Produkt ohne gespeicherte Vorlage überspringt das Werkzeug (erst abgleichen). Der Stand eines Produkts bleibt.
Lässt sich auch nur **eine** alte Platzierung nicht abbilden, ist das ganze Produkt **nicht bestellbar** (fail-closed):
`place_order` sagt nur „Dieses Produkt ist gerade nicht bestellbar.“ (ebenso bei allem, was die Kundschaft nicht selbst lösen kann: Produkt nicht aktiv oder gesperrt, nicht lieferbar, kein Preis, unter dem Mindestpreis, fehlende Druckvorlage oder Druckdatei, unpassender Aufbau, fehlende Gamertag-Datei - der Grund steht mit Produkt und Variante als Warnung im Log und, wo er zum Aufbau gehört, in der Vorab-Prüfung; ein fehlender Gamertag oder ein Gamertag ohne Mitgliedschaft bleiben eigene Meldungen), die Vorab-Prüfung zeigt den Punkt „Druckflächen
umgestellt“ rot mit Fläche und Grund, bis Schritt 3 neu gespeichert ist.

### Generator und Ablage

`compose_print_file(width_px, height_px, dpi, layers)` ist rein (ohne Datenbank): genau ein PNG in der Pixelgröße der
Vorlage, transparent, sRGB-Pixel, im PNG **nur die DPI** als Metadatum, **deterministisch** (gleiche Eingaben = gleiche
Prüfsumme). Abgelehnt wird mit Zahlen in px, cm und Zoll: ein Motiv außerhalb der Fläche bzw. des Sicherheitsrands, ein
Rastermotiv mit zu wenig DPI bei der gewählten Größe (mit der nötigen Pixelbreite), mehr als 80 Millionen Pixel, eine
Grunddatei in anderer Größe. Unter der Warnschwelle gibt es einen Hinweis.

**Motive an einer Stelle:** `shop_print_files._motif_source` nimmt für die Shirtfarbe die Fassung über
`shop_motifs.file_for_garment` (hell oder dunkel samt Version; Seitenverhältnis aus der viewBox bzw. den Pixeln; bei SVG
keine DPI-Grenze), `_motif_png` rastert genau diese Fassung mit `shop_motifs.render_motif_png(…, version=…)` in der
Breite des Rahmens - SVG scharf, ein altes PNG wie bisher skaliert. Die Fassung samt Version steckt im `layout_hash`
(neue Version = neue Druckdatei), Schritt 3 zeigt in der Vorschau das Bild genau dieser Fassung, und die Bestellung
friert sie ein (`designs` mit `variant` und `version`). Tests ersetzen beide Funktionen durch einen Fake.

**„Druckdateien erzeugen“** (`POST /api/admin/shop/products/{id}/print-files`) erzeugt je Fläche, Farbe und Gruppe nur,
was fehlt oder veraltet ist (`layout_hash`: Maße der Vorlage, Rahmen, Motiv-Fassung, Generator-Version). Dieselben
Pixel ergeben keine neue Version. Eine Sperre je Produkt verhindert doppeltes Erzeugen. Protokoll `shop.print_file.add`.

**Ablage** `shop_print_files` wie die Designs: eigene Datei (`UPLOAD_DIR/shop-designs/`), SHA-256, Zufallsschlüssel mit
256 Bit, öffentlich unter `/api/shop/print-files/<schlüssel>/<name>.png` (Name der Grunddatei:
`<produkt>-<fläche>-<farbe>-v<version>.png`, einer Bestelldatei: `druck-<prüfsumme16>.png` - nie ein Name).
Grunddateien (`purpose = "base"`) zählen je Produkt, Fläche, Gruppe und Farbe hoch (eindeutiger Index).

**Fertige Datei (Hintergrund):** `POST /api/admin/shop/print-files/upload` (Formular `file`, `product_id`, `placement`,
`color`, optional `group`) - wird **exakt** gegen die Vorlage geprüft: genau die Pixel der Vorlage, oder dasselbe
Seitenverhältnis mit mehr Pixeln (dann auf die exakte Größe verkleinert); kleiner oder anderes Seitenverhältnis wird
mit px, cm und Zoll abgelehnt. Neu kodiert wie ein Design (#1708). Höchstens 50 MB am Eingang (`body_limits`, nginx
51 MB). Ob eine Datei echte Details hat oder nur hochskaliert ist, misst keine Prüfung - die Antwort sagt „am Muster
prüfen“. Liegen Motive auf der Fläche, wird die Grunddatei gleich danach erzeugt (#2141).

**Vorschau:** `GET /api/admin/shop/products/{id}/preview?placement=&color=` - die Druckdatei über dem Vorlagenbild
(Sicherheitslinien) auf der Shirtfarbe von Printful, mit einem Beispielnamen im Platzhalter, als PNG (900 px breit);
bei einer fertigen Datei der Hintergrund dieser Farbe, darüber die Ebenen (#2141).
Im Admin rechnet die Seite dieselbe Lage live (`shopLayout.js`), Feinjustieren per Zahl, Ziehen mit Einrasten oder
Pfeiltasten (Umschalt: 1 cm, siehe „Präzise setzen“). Bei ungespeicherten Änderungen sind nur die Ebenen gedimmt, solange der Server die Pläne rechnet - das Shirt
nie; ohne Berechnung (nichts gewählt, blockiert) wird nichts gedimmt (#2105).
`GET /api/admin/shop/products/{id}/print-files/{file_id}` zeigt eine Grunddatei, mit `?thumb=1` verkleinert (höchstens
1200 px) - so zeigt Schritt 3 den Hintergrund der Vorschau-Farbe in der Druckfläche. Das Vorschaubild entsteht beim
Hochladen und liegt neben der Datei (`thumb_ref`); bei älteren bzw. erzeugten Dateien einmal beim ersten Abruf
(Sperre je Prüfsumme, nie doppelt). Auch die Vorschau-PNG nimmt dieses Bild, nie die volle Datei.

### Allover: Hintergrund mit Ebenen (#2141)

Für ein Allover-Trikot gibt es fertige Hintergründe je Fläche (vorne und hinten 4950 × 6750 px, Ärmel 4950 × 2250 px),
ohne Schrift und Logo. Vereinslogo, Name und Nummer kommen als eigene Ebenen darauf.

- **Art „Fertige Druckdatei als Hintergrund“** (`mode = "upload"`): je Fläche und Farbe eine hochgeladene Datei der
  ganzen Fläche. Darüber liegen Ebenen wie bei „Motiv und Position“ - Motive aus dem Reiter Motive (mehrere je Fläche,
  bis `MAX_LAYERS`), Gamertag und Vereinsnummer, mit Vorgabe, Größe, Feinjustieren und Vorschau.
- **Grunddatei** je Fläche und Farbe = Hintergrund plus Motive (`compose_print_file(…, base=Hintergrund)`, Herkunft
  `composed`, in `sources` zuerst der Hintergrund). Gamertag und Nummer kommen je Bestellung darüber. Der `layout_hash`
  enthält die Prüfsumme des Hintergrunds: ein **neuer Hintergrund** oder eine geänderte Ebene macht die Grunddatei
  „veraltet“ (für die Bestellung zählt nur die neueste erzeugte Datei, `current_base`, nie der Hintergrund allein).
  Nach dem Hochladen wird sie gleich erzeugt; „Druckdateien erzeugen“ holt nach, was fehlt.
- **Ohne Motive** bleibt alles wie vor #2141: die hochgeladene Datei ist selbst die Grunddatei, mit derselben Prüfsumme -
  auch, wenn die Motive nachträglich entfernt werden (dann zählt die neueste hochgeladene, nicht die ältere erzeugte;
  kommt ein Motiv zurück, wieder die erzeugte). Vor #2141 blendete Schritt 3 Motive in dieser Art aus und druckte sie nicht; solche Zeilen (ohne
  `background_layers`) bleiben so, bis Schritt 3 neu gespeichert wird - der Admin sagt das an der Fläche.

**Fassung aus dem Hintergrund.** Ein Allover-Trikot hat bei Printful oft die Grundfarbe „weiß“, wird aber ganz dunkel
bedruckt - nach der Shirtfarbe käme die Fassung für helle Shirts, also das falsche Logo. Darum entscheidet je Ebene, in
dieser Reihenfolge (`shop_print_files.decide_surface`):

1. die Ebene selbst: „Fassung: hell/dunkel“ (`variant`), etwa bei gemischtem Hintergrund;
2. der Hintergrund unter der Ebene: die **mittlere relative Luminanz** (WCAG, linear gemittelt) im Rahmen der Ebene,
   gegen die Schwelle der Motive (`shop_motifs` `threshold`, Vorgabe 0,18 - dieselbe wie bei Shirtfarben). Durchsichtige
   Stellen zählen als Untergrund nach 3. bzw. 4. Gemessen wird über ein Raster (96 Zellen an der längeren Seite, je
   Zelle mittlere Luminanz × Deckkraft und Deckkraft als 16-Bit-Werte, rund 37 KB): es entsteht beim Hochladen und
   steht an der Zeile (`luma`); einer älteren Datei ohne Raster wird es einmal nachgetragen (Sperre je Prüfsumme).
   Planung, Vorschau und Bestellung öffnen die volle Datei dafür nie;
3. die Vorgabe des Produkts: „Untergrund gilt als hell/dunkel“ (`print_surface`, Vorgabe „wie Printful-Farbe“);
4. die Shirtfarbe wie bisher (Ausnahmen je Farbe am Motiv, `inks_for_garment`).

Hell bzw. dunkel wählt die **Fassung des Motivs** (`shop_motifs.file_for_surface`; ein Motiv ohne Fassung für helle
Shirts druckt die Hauptdatei) und die **Farbe von Gamertag und Vereinsnummer** (`shop_gamertag.ink_for_surface`: die
Farben der Shirtfarbe, dann die Vorgabefarbe, dann die übrigen - die erste mit Kontrast ab 3 gewinnt, sonst die mit dem
höchsten). Die Entscheidung steht im Plan (`surface`, `ink`); Vorschau, Planung, Grunddatei und Bestelldatei lesen sie
dort. Schritt 3 zeigt sie je Ebene und Vorschau-Farbe, etwa „Fassung: dunkel (aus Hintergrund) · Farbe: Vereinsblau“;
der Beispielname kommt in dieser Farbe (`name-sample?ink=`).

**Farbe des Namens fest.** Je Gamertag- bzw. Vereinsnummer-Ebene „Farbe: automatisch (Kontrast)“ (Vorgabe) oder fest
eine Farbe der Gamertag-Regeln (`ink`, Kennung der Farbe; eine andere lehnt das Speichern ab). Plan, Vorschau und
Bestelldatei nehmen dieselbe Wahl; gibt es die Farbe in den Regeln nicht mehr, gilt wieder automatisch. Schritt 3 zeigt
„Farbe: Weiß (fest)“.

**Allover-Trikot einrichten** (Verwaltung → Finanzen → Shop → Produkte):

1. Schritt 1 und 2: das Trikot von Printful wählen, Farben und Größen anbieten.
2. Schritt 3: je Fläche (Vorderseite, Rückseite, Ärmel) „Fertige Druckdatei als Hintergrund“ wählen. Logo, Gamertag und
   Vereinsnummer als Ebenen dazu, Position und Größe setzen. Wo der Hintergrund gemischt hell und dunkel ist, die
   Fassung je Ebene von Hand wählen. „Untergrund gilt als“ nur ändern, wenn eine Fläche ohne Hintergrunddatei bleibt.
3. **Speichern** - erst danach erscheint je Farbe das Hochladen („Erst speichern, dann je Farbe hochladen“).
4. Je Farbe und Fläche den Hintergrund hochladen: genau die Pixel der Vorlage (oder größer im selben Seitenverhältnis).
   Die Grunddatei mit den Motiven entsteht dabei gleich; die Vorschau zeigt den Hintergrund unter den Ebenen.
5. Vorschau je Farbe prüfen (Fassung, Namensfarbe, Lage), dann Schritt 4 und 5 wie bei jedem Produkt - und ein
   Testentwurf an Printful (#2062). Ob die Datei echte Details hat oder nur hochskaliert ist, zeigt erst das Muster.

Blockiert das Speichern, nennt die Meldung die betroffenen Flächen und springt hin (etwa eine Fläche in „Motiv und
Position“ ohne Ebene oder ein fester Text ohne Text).

### Trikot einrichten (#2142)

Auf dem Rücken oben der Name, darunter groß die Nummer (Wunschnummer bzw. Vereinsnummer, #2034), ganz unten der
Vereinsname; vorne das Logo und eine kleine Nummer. Schritt für Schritt (Verwaltung → Finanzen → Shop → Produkte):

1. Schritt 1: Personalisierung „Gamertag und Vereinsnummer“ wählen (sonst lässt die Vorlage Name bzw. Nummer aus und
   sagt das), das Trikot von Printful laden. Schritt 2: Farben und Größen.
2. Schritt 3, Rückseite: bei einem Allover-Trikot „Fertige Druckdatei als Hintergrund“ (Abschnitt Allover), sonst
   „Motiv und Position“. Dann unter den Ebenen **„Trikot Rücken“** klicken: Name, Nummer und Vereinsname stehen mittig
   untereinander, in der Sportschrift Saira Condensed Black. Die Vorlage ersetzt die Ebenen dieser Fläche.
3. Den **Vereinsnamen** im Feld „Text“ prüfen. Größen in cm anpassen: die Vorschau zeigt Beispielname und
   Beispielnummer in echter Größe auf dem Hintergrund; was hinausragt, ist rot, und der Hinweis unter den Feldern nennt
   die Grenze der Fläche in cm. Auf einer kleineren Fläche kürzt die Vorlage Höchstbreite und Texthöhe auf die Fläche;
   auf einem T-Shirt-Rücken trotzdem kleiner stellen (etwa Name 4 cm, Nummer 11 cm, Vereinsname 2,5 cm). „Mindesthöhe“
   sagt, bis wohin ein langer Name bzw. eine vierstellige Nummer verkleinert wird - die höchste Wunschnummer muss so
   hineinpassen, sonst lehnt das Speichern ab; passt der längste erlaubte Name nicht, steht ein Hinweis an der Ebene.
4. Wenn gewünscht eine **Kontur** (etwa 0,3 cm) - die Farbe wählt sich nach Kontrast zur Schrift, oder fest.
   **Farbe** der Schrift: automatisch nach dem Untergrund oder fest.
5. **Ausrichten:** „Mittig auf Fläche“ setzt eine verschobene Ebene zurück in die Mitte; „Abstand zur Ebene darüber“
   stellt den sichtbaren Abstand in cm ein (Grundlinie oben bis Oberkante unten). Genau setzen geht mit den Zahlen
   „Von oben“ und „Von der Mitte“ je Ebene, mit „Ausrichten an“ einer anderen Ebene oder in **„Groß bearbeiten“** mit
   Zoom (Abschnitt „Präzise setzen“).
6. Vorderseite: **„Trikot Brust“** - Logo links (von vorne gesehen), kleine Nummer rechts auf derselben Höhe. Das Motiv
   aus der Liste wählen.
7. **Speichern**, bei Allover je Farbe den Hintergrund hochladen, „Druckdateien erzeugen“: der Vereinsname kommt in die
   Grunddatei, Name und Nummer je Bestellung. Danach Vorschau je Farbe und ein Testentwurf an Printful (#2062).

Die Größen und Abstände der Vorlagen sind Positions-Vorgaben (Abschnitt oben) und lassen sich dort ändern. Seit #2150
wird die Vereinsnummer je Bestellung gedruckt (Abschnitt „Bestellung“) - der Prüfpunkt „Vereinsnummer im Druck“ aus
#2142 ist weg. Der Testentwurf druckt die Beispielnummer (höchste Wunschnummer, Vorgabe 99).

### Bestellung

`place_order` friert je Position **je Fläche genau eine Datei** ein (`print_files`): ohne Namen die geltende Grunddatei
(die zum Aufbau und zur Vorlage passen muss, sonst „nicht bestellbar“); mit Gamertag eine **eigene** Datei für genau
diese Position: Grunddatei plus Gamertag am Anker (`shop_gamertag.store` legt den Namen als Bestelldatei ab, Farbe aus
dem Plan: nach `inks_for_garment`, bei entschiedenem Untergrund nach `ink_for_surface`, #2141). Die Motiv-Fassungen stehen weiter in `designs` (für die Aufbewahrung ihrer Adressen). Kommt die
Bestellung nicht zustande (gleichzeitiger Aufruf, spätere Position nicht bestellbar), sind die eigenen Dateien wieder
weg.

**Vereinsnummer (#2150, Teil von #1727).** Hat eine Fläche eine Vereinsnummer-Ebene (`shop_print_files.prints_number`),
druckt die Bestellung die **Wunschnummer** (#2034) - nie die Mitgliedsnummer aus `memberships` („TLS-2026-0001“):

1. **Datenquelle:** `jersey_numbers.print_number` liest den eigenen Spiegel - nur solange die Nummer vergeben ist
   (`number_key`) und das Konto berechtigt ist (`ELIGIBLE_STATUSES`: aktiv, Ehrenmitglied, ruhend). Die Anfrage
   bringt nie eine Nummer.
2. **Einwilligung je Position:** `lines[].number_consent: true` (der Haken im Checkout). Gespeichert an der Position
   als `number_consent` mit `given_at` (Zeitpunkt der Bestellung), `version` und `text`
   (`shop_orders.NUMBER_CONSENT_VERSION`/`NUMBER_CONSENT_TEXT`; die Kasse holt beides über
   `shop_orders.number_consent_terms()`). Ändert sich der Text, bekommt er eine neue Fassung. Der Warenkorb speichert
   den Haken nicht.
3. **Ablehnen** mit klarem Satz, bevor eine Datei entsteht: Nicht-Mitglied bzw. öffentlicher Kauf („die Vereinsnummer
   gibt es nur für Vereinsmitglieder“), keine Nummer („du hast noch keine Vereinsnummer …“), kein Haken („… brauchen wir
   deine Einwilligung …“). Ein Haken bei einem Produkt ohne Nummer wird still übergangen und nicht gespeichert (etwa,
   wenn sich der Aufbau zwischen Warenkorb und Kasse geändert hat). Die Nummer steht in keiner Meldung, keinem Log,
   keinem Ereignis und keiner Mail.
4. **Datei:** wie beim Gamertag eine **eigene** Datei der Fläche (`kind = "personal"`), auch wenn die Fläche nur eine
   Nummer hat. `_personal_file` setzt Gamertag **und** Nummer zusammen: je Ebene `shop_gamertag.store(…, kind="number")`
   mit den Regeln der Ebene (Größe, Schrift, Kontur) und der Farbe aus dem Plan - genau wie Vorschau und Beispiel, ohne
   Wortfilter. Die Nummerndatei liegt in `shop_gamertag_files` mit `kind = "number"`; die Bestelldatei nennt sie in
   `number_file_id` (neben `gamertag_file_id`). Passt die Nummer nicht in die Ebene (etwa vier Stellen bei zu kleiner
   Höchstbreite), ist die Position „nicht bestellbar“; der Grund ohne Nummer steht im Log.
5. **Sichtbar** nur für das Mitglied (Auskunft; die eigene Bestellansicht kommt mit der Kasse, #1712) und die Finanzen
   (`GET /api/admin/shop/orders/{id}`, Bereich Finanzen; Oberfläche: Bestellübersicht, #1723).

**Datenschutz:** Eine Bestelldatei mit Gamertag bzw. Nummer ist personenbezogen (das PNG zeigt Name bzw. Nummer) -
`user_id`, Bestellung und Position an der Zeile, nie Name oder Nummer als Text. Auskunft unter `shop_print_files` und
`shop_gamertag_files` (ohne Schlüssel und Ablageort), Kontolöschung wie bei den Gamertag-Dateien
(`shop_print_files.erase_for_user`, `shop_gamertag.erase_for_user`, ausstehende Löschungen im Job `ops_retention`);
kommt eine Bestellung nicht zustande, sind beide sofort weg (`discard_order_files`). Grunddateien gehören zum Katalog.
Mit der gelöschten Datei gehen auch alle Angaben, aus denen sich Name oder Nummer durch Durchprobieren zurückrechnen
ließen (`render` ist deterministisch, es gibt höchstens 10.000 Nummern): an den Text-Dateien `CONTENT_FIELDS` aus
`shop_gamertag` (Prüfsumme, Dateigröße, Textbreite, Texthöhe, „verkleinert“), an der Bestelldatei Prüfsumme,
Dateigröße und Dateiname (`shop_print_files.CONTENT_FIELDS`) und an der Bestellposition `print_files[].sha256`. Die
Zeilen bleiben nur als Nachweis „Datei war da, gelöscht am“. Kein Ablauf braucht diese Prüfsummen danach: solange ein
offener Printful-Auftrag die Datei braucht, steht die Löschung noch aus und alles bleibt.

### Vorab-Prüfung

Neu: **Druckvorlage von Printful** (geladen, höchstens 14 Tage alt, letzte Änderung mit Sätzen) und **Druckdateien je
Farbe**: jede Fläche mit Motiv (bzw. fertiger Datei) hat für jede angebotene Farbe (und Gruppe) eine gültige Datei zum
aktuellen Aufbau und zur aktuellen Vorlage; fehlt sie oder ist sie veraltet, nennt die Prüfung Fläche und Farbe.
Der Prüfpunkt **Vereinsnummer im Druck** (`member_number_print`, #2142) ist mit #2150 weggefallen: die Nummer wird je
Bestellung gedruckt.

### Produktsuche (Schritt 1)

Die Nummer eines Katalogprodukts steht im Printful-Dashboard nirgends. `GET /api/admin/shop/printful-catalog` sucht im
Katalog: geladen über `GET /v2/catalog-products` (seitenweise je 100, Verkaufsregion Europa) und
`GET /v2/catalog-categories`, zwischengespeichert in `shop_printful_catalog` (ein Tag; Sperre gegen doppeltes Laden;
scheitert Printful, bleibt der letzte Stand). **Printful v2 hat keinen Textfilter** - gesucht wird lokal über Name,
Marke, Modell und Art (deutsche Wörter wie „Trikot“, „Tasse“, „Kappe“ finden die englischen Namen), mit Filter nach
Kategorie samt Unterkategorien. Ein eingefügter **Dashboard-Link** (`…/dashboard/custom/mens/shirts/unisex-classic-tee-gildan-5000?…`)
findet das Produkt über den Namen in Kleinbuchstaben mit Bindestrichen - die API liefert keinen Slug, darum zählt nur
ein eindeutiger Treffer. Die Nummer von Hand bleibt als Notfall. Ein Produkt je Modell: Farben und Größen kommen in
Schritt 2.

## Mockups und Produktbilder (#1710)

Code: `backend/services/shop_mockups.py`, Routen `backend/routes/shop_mockup_routes.py` (Finanzen) und
`shop_catalog_routes.py` (Käufer), Job `shop_mockups` (`services/scheduler.py`). Printful wird **nie beim Aufruf einer
Seite** gefragt: Bilder werden einmal erzeugt, abgelegt und selbst ausgeliefert.

- **Auftrag je Farbe:** eine angebotene Variante der Farbe (erste Größe mit Printful-Zuordnung), alle Flächen mit genau
  den Dateien, die eine Bestellung schicken würde (`shop_print_files.freeze_line`) – mit Beispiel-Gamertag
  („GAMERTAG“) und Beispielnummer, wo der Aufbau sie vorsieht. Die Beispieldateien sind nach dem Auftrag wieder weg.
  Printful liefert je Fläche ein Bild; daraus wird die Ansicht (vorne, hinten …). Voraussetzung: gültige Druckdateien
  der Farbe und eine öffentliche https-Adresse der Website (`PUBLIC_BACKEND_URL`), sonst scheitert der Auftrag mit
  Grund.
- **Ansicht je Fläche (#3010):** Printful erzeugt ein Bild je Variante, **Mockup-Stil** und Platzierung; zeigt ein Stil
  eine Fläche nicht (Rückansicht für „vorne“), kommt dasselbe Bild unter mehreren Platzierungen. Der Auftrag nennt daher
  je Fläche einen Stil aus `mockup-styles` (`pick_styles`: Ansicht wie die Fläche, etwa „Back“ für `back`) als
  `mockup_style_ids`; die Antwort wird über `style_id` zugeordnet (`choose_images`), dasselbe Bild liegt nie unter zwei
  Ansichten. Ohne Stile (Abruf gescheitert) wählt Printful selbst, mehrdeutige Bilder fallen dann weg. Seit dieser
  Änderung (Fingerabdruck-Version 2) gelten ältere Mockups als veraltet – „Fehlende Mockups erzeugen“ macht sie neu.
- **Warteschlange** (`shop_mockup_jobs`): „Mockups erzeugen“ (`POST /api/admin/shop/products/{id}/mockups`, Protokoll
  `shop.product.mockups`) legt je Farbe einen Auftrag an – ohne `force` nur, wo kein aktuelles Mockup da ist. Je Produkt
  und Farbe höchstens ein offener Auftrag (eindeutiger Index auf `active_key`); ändert sich der Aufbau, während Printful
  arbeitet, folgt danach ein neuer.
- **Drosselung:** Printful erlaubt laut Doku 2 bis 10 Mockup-Aufgaben je Minute (`manifest.json`, `rate_limit`). Der Job
  (alle 20 Sekunden) schickt höchstens `SHOP_MOCKUP_TASKS_PER_MINUTE` (1 bis 10, Vorgabe 2) im gleitenden Fenster von
  60 Sekunden. 429 hält die ganze Warteschlange bis `Retry-After` an (mindestens 60 s); 429, 5xx, Zeitüberschreitung
  und nicht abrufbare Bilder wiederholen mit wachsender Pause (30 s, 2, 5, 15 Minuten), nach 5 Versuchen „fehlgeschlagen“.
  400/401/403 und eine von Printful gescheiterte Aufgabe scheitern sofort mit Grund.
- **Abholen:** Der Vertrag (v2) beschreibt für Mockups keinen Webhook – der Job fragt den Stand ab
  (`get_mockup_task`); nach 15 Minuten ohne Ergebnis wird neu geschickt. Kommt einmal ein Webhook dazu, reicht er als
  Auslöser für denselben Abruf.
- **Ablage:** Bilder nur von den Printful-Hosts (`shop_print_templates.IMAGE_HOSTS`), nur PNG/JPG bis 12 MB und
  40 Mio. Pixel, ohne Weiterleitung; neu kodiert als WebP in 480/960/1600 px unter `UPLOAD_DIR/shop-images` – nie die
  Originaldatei, keine Metadaten. Je Bild eine Zeile in `shop_product_images` (Quelle `mockup`, Farbe, Ansicht, Alt-Text
  aus Titel, Farbe und Ansicht, Reihenfolge, Titelbild, `published`, Fingerabdruck).
- **Veraltet:** Der Fingerabdruck je Farbe deckt Aufbau, Vorlage, Art und die geltende Grunddatei jeder Fläche ab.
  Ändert sich etwas, gilt das Mockup als veraltet, die Prüfung meldet die Farbe. Ein neues Bild ersetzt das alte
  derselben Farbe und Ansicht – Reihenfolge, Titelbild, Freigabe und ein von Hand gesetzter Alt-Text gehen mit; die
  Dateien des alten werden sofort gelöscht.
- **Aufbewahrung:** Der tägliche Job `ops_retention` löscht abgeschlossene Aufträge und Zeilen ersetzter Bilder nach
  30 Tagen und liegengebliebene Beispieldateien abgebrochener Aufträge. Standard-Mockups enthalten keine Personendaten.
- **Admin:** `GET /api/admin/shop/products/{id}/mockups` (Stand je Farbe, letzte Aufträge, Bilder auch nicht
  freigegebene), `GET …/images/{id}/{breite}.webp`. Alles nur Finanzen.
- **Für Käufer:** siehe [Shop-Seiten](#shop-seiten-1712) – nur freigegebene Bilder, Sichtbarkeit wie das Produkt.
- **Galerie** (`backend/services/shop_gallery.py`, Seite `frontend/src/pages/admin/ShopGallery.jsx` in Schritt 5
  „Prüfen und veröffentlichen“): Stand der Mockups je Farbe mit „Fehlende Mockups erzeugen“ und „Alle neu erzeugen“,
  dazu alle Bilder des Produkts. Eigene Fotos über `POST /api/admin/shop/product-images/upload` (PNG/JPG, höchstens
  `SHOP_PHOTO_MAX_MB`, Vorgabe 20 MB, auch in nginx; mindestens 480 px breit; dieselbe Bildprüfung wie die Motive –
  kein SVG, Pixelgrenze, Metadaten weg – und dieselben WebP-Breiten). **Alt-Text Pflicht** (3 bis 200 Zeichen) beim
  Hochladen und Ändern. Farbe (eine angebotene) und Ansicht (Fläche des Produkts) frei; bei Mockups legt Printful beides
  fest. Freigabe, Titelbild (nur freigegeben), Reihenfolge (`PUT …/images/order` mit allen Bildern), Löschen
  (`DELETE …/images/{id}`, ein gelöschtes Mockup fehlt danach der Prüfung). Höchstens 40 Bilder je Produkt; jede
  Änderung im Protokoll (`shop.product.images`), nacheinander je Produkt. Archivierte Produkte nicht.
- **Gamertag-Mockup in der Kasse** (`backend/services/shop_buyer_mockups.py`, Sammlung `shop_buyer_mockups`, Seite
  `frontend/src/pages/user/CheckoutMockups.jsx`): je Position mit Gamertag ein Mockup von Printful mit **dem eigenen
  Namen** in genau der Variante aus dem Warenkorb. Die Kasse fordert es beim Öffnen an (`POST
  /api/shop/checkout/mockups`, Positionen nur aus dem eigenen Warenkorb) und fragt alle 5 Sekunden nach (`GET`), bis
  es fertig ist; die Bilder gibt `GET /api/shop/checkout/mockups/{id}/{ansicht}/{breite}.webp` nur dem eigenen Konto
  (`no-store`, `nosniff`).
  - **Warteschlange:** dieselbe wie die Produkt-Mockups und dasselbe Fenster (`SHOP_MOCKUP_TASKS_PER_MINUTE`), Käufer
    zuerst – dort wartet jemand. 429/5xx wie oben.
  - **Drosselung je Käufer:** Anfordern höchstens 6-mal in 5 Minuten (`shop_buyer_routes.LIMITS["mockup"]`) und
    höchstens 6 offene Aufträge je Konto (`OPEN_PER_BUYER`).
  - **Bestellen:** `shop_checkout.place` bestellt nur, wenn jede Position mit Gamertag ein fertiges, aktuelles Mockup
    hat (Schlüssel aus Variante, Gamertag und Fingerabdruck des Aufbaus). Sonst kommt ein Satz, was fehlt: anfordern,
    warten, gescheitert (noch einmal anfordern) oder „keine Vorschau möglich“. Die Bestellung bleibt dann aus – niemand
    soll etwas bezahlen, das er nicht gesehen hat.
  - **Personendaten:** der Gamertag-Text steht nur, solange der Auftrag läuft; danach bleibt der Schlüssel. Die
    Druckdateien des Auftrags sind danach weg. Ohne Bestellung wird das Mockup nach 2 Tagen gelöscht, ein bestelltes 90
    Tage nach dem Abschluss der Bestellung (wie die Druckdateien, `ops_retention`). Die Kontolöschung löscht alles; die
    Auskunft nennt Produkt, Variante, Stand und Bestellung.
  - Positionen nur mit Vereinsnummer (ohne Gamertag) brauchen kein eigenes Mockup – die Nummer zeigt erst die
    Druckdatei der Bestellung.
- **360°/3D:** nicht gebaut. Printful liefert je Fläche feste Ansichten, keine Bildserie. Dafür bräuchte es je Produkt
  und Farbe eine Bildserie (etwa 24–36 Fotos im Kreis, gleiches Licht, freigestellt) oder ein lizenziertes 3D-Modell
  (glTF) mit Textur in Druckgröße, dazu einen Betrachter mit 2D-Rückfall und „Bewegung reduzieren“. Die Druckposition
  muss der Druckdatei entsprechen – ein rein optisches Drehen eines Mockups wäre ein Fake.

Tests: `backend/tests/test_shop_mockups_unit.py` (Warteschlange, Drosselung, langsamer Anbieter, 429/5xx, gescheiterte
Aufgabe, fremde Bildadressen, Veralten, Prüfung vor dem Veröffentlichen, Aufräumen) und
`backend/tests/test_shop_mockups_flow.py` (Rechte, Käufer-Sichtbarkeit der Bilder), `backend/tests/test_shop_gallery_flow.py`
(Alt-Text fehlt → abgelehnt, Bildprüfung, Freigabe, Reihenfolge, Titelbild, Löschen, Protokoll, Rechte) und
`frontend/src/pages/admin/ShopGallery.test.jsx`. Gamertag-Mockup in der Kasse: `backend/tests/test_shop_buyer_mockups_unit.py`
(eigener Name und eigene Variante, Käufer zuerst im gemeinsamen Fenster, langsamer Anbieter, Fehler sperrt die
Bestellung, anderer Gamertag oder Aufbau → neues Mockup, Deckel je Käufer, Aufräumen und Kontolöschung),
`backend/tests/test_shop_buyer_mockups_flow.py` (Zugang, keine Vorschau möglich → keine Bestellung, Bild nur fürs
eigene Konto, Drosselung je Konto), `backend/tests/test_shop_order_mockups_flow.py` (Mockup in der Bestellübersicht:
bestätigtes Mockup, Rückfall auf die Produktbilder, Bild nur für Finanzen und nur über die eigene Bestellung), `frontend/src/pages/user/CheckoutMockups.test.jsx` und
`frontend/e2e/shop-checkout.spec.js`.

## Gamertag-Druckdatei (#1711)

Code: `backend/services/shop_gamertag.py`, Routen `backend/routes/shop_gamertag_routes.py`, Seite
`frontend/src/pages/admin/AdminShopGamertagPage.jsx` (Verwaltung → Finanzen → Shop → Reiter **Gamertag**). Teil 1:
Renderer, Regeln, Testdatei und Vorbelegung. Der Käufer-Ablauf folgt mit #1712/#1713, Mockups mit #1710, der
Testentwurf an Printful mit #2062.

**Schrift.** Fest eingebunden unter `backend/static/fonts` - dieselben Dateien wie die Website
(`frontend/public/fonts`, lateinischer Zeichensatz mit Umlauten und ß), alle unter der **SIL Open Font License 1.1**
(Lizenztexte `OFL-Rajdhani.txt`, `OFL-Outfit.txt`, `OFL-Unbounded.txt` daneben). Zur Wahl: Rajdhani Bold (Vorgabe,
schmal - passt zum Richtwert „7 Zeichen ≈ 2,4 Zoll“), Outfit Bold/ExtraBold, Unbounded ExtraBold. Die Rajdhani-Datei
hat gleich breite Ziffern (eigene Ableitung, `scripts/build_web_fonts.py`; die Lizenz erlaubt das). Für Trikots (#2142)
dazu **Saira Condensed Black** als Sport- und Blockschrift (`saira-condensed-latin-900.woff2`) - unverändert aus dem
npm-Paket `@fontsource/saira-condensed@5.3.0` (Datei `files/saira-condensed-latin-900-normal.woff2`, Quelle Google
Fonts wie die übrigen), SHA-256 `28e7f85ac4b26a1b9f2070fa6867c073457412414def415e9bd6387e7f3228f8` (steht an
`shop_gamertag.FONTS`, ein Test prüft sie), Lizenz `LICENSE` des Pakets als `OFL-SairaCondensed.txt` daneben. Nur im
Backend, die Vorschau rendert der Server. Nachbauen: `npm pack @fontsource/saira-condensed@5.3.0`, die Datei kopieren
und die Prüfsumme vergleichen. Je Textebene in Schritt 3 wählbar, auch als Schrift der Gamertag-Regeln.

**Renderer** (Pillow, ohne Netz und ohne Dateizugriff - die Schrift wird einmal in den Speicher gelesen):

- PNG mit Transparenz, Farbe überall und Deckkraft aus der Schrift (keine dunklen Ränder), im PNG nur die DPI.
- **Texthöhe** 0,5 Zoll (1,3 cm), gemessen an der Höhe der Großbuchstaben (umschaltbar auf „Schriftgröße“).
  **Höchstbreite** 3,5 Zoll (8,9 cm). Passt ein Name nicht, wird er bis **0,4 Zoll** (1 cm) verkleinert (Hinweis im
  Admin); passt er dann immer noch nicht, lehnt der Server mit Begründung in Zoll und cm ab.
- **300 DPI** wie die Löwen-Datei (einstellbar 300 bis 600).
- **Gleiche Leinwand für jeden Namen:** Höchstbreite × feste Höhe (aus Ober- und Unterlängen bei voller Texthöhe),
  der Name je nach Regel mittig, links oder rechts. Die **senkrechte Mitte der Großbuchstaben liegt genau auf der
  halben Höhe** - das ist der Anker (`anchor_y_in`), den die Produktverwaltung (#1707) auf die Mitte des Löwen legt.
  Damit braucht jede Variante nur eine Platzierung, egal wie lang der Name ist.
- **Deterministisch:** gleicher Text, gleiche Farbe und gleiche Regeln ergeben Byte für Byte dieselbe Datei und
  dieselbe Prüfsumme. `rules_hash` hält fest, was die Pixel bestimmt (Regeln, Prüfsumme der Schriftdatei,
  `RENDERER_VERSION`).

**Regeln** (Dokument `settings` mit `id = "shop_gamertag"`, nur Finanzen, mit Grund, Protokoll
`shop.gamertag.rules` mit vorher/nachher): Schrift, Bezug der Texthöhe, Texthöhe, Mindesthöhe, Höchstbreite (höchstens
so breit wie der Druckbereich der Platzierung „Brust links – Namensfeld“, #1708), DPI, Ausrichtung, Mindest- und
Höchstlänge (Vorgabe 2 bis 16), zusätzlich erlaubte Zeichen (Vorgabe Leerzeichen, `_ - .`, Umlaute und ß; Buchstaben
A–Z und Ziffern gehen immer; nur lateinische Zeichen, die die Schrift kennt), Wortfilter und **Farben**: je Farbe
Kennung, Bezeichnung, Farbwert und Shirtfarben. Mehrere Farben je Shirtfarbe sind erlaubt (etwa Weiß und Vereinsblau
auf Schwarz, die erste ist die Vorgabe, `inks_for_garment`); Vorgabefarbe Vereinsblau `#23AAE1` (Rolle `brand`).

**Prüfung des Namens:** Unicode zusammengesetzt (NFC; Vollbreite und Ähnliches werden nicht still umgedeutet), Rand
getrimmt, innen ein Leerzeichen; abgelehnt mit Begründung: leer, zu kurz, zu lang, **Emojis und Symbole**,
Steuerzeichen (Tabulator, unsichtbare Zeichen, Richtungswechsel), nicht erlaubte Zeichen (die Begründung nennt nur
diese Zeichen, nie den ganzen Namen). Danach der **Wortfilter der Moderation** (`services/word_filter.py`):
„zurückhalten“ lehnt immer ab, „markieren“ nach Vorgabe ebenfalls (ein Druck lässt sich nicht zurücknehmen; in den
Regeln abschaltbar, dann nur ein Hinweis). Der Admin-Test legt keinen Fund in der Moderation an.

**Kein Name im Log:** Der Gamertag steht nie im Log, nie im Protokoll der Adminaktionen und nie an der Datei-Zeile -
nur in der Datei selbst und (später) an der Bestellposition. Tests prüfen das mit einem Testnamen.

**Ablage** in `shop_gamertag_files` (Herkunft `origin = "gamertag"`; hochgeladene Designs tragen seit #1711
`origin = "upload"`): Datei im Speicher der Designs (`UPLOAD_DIR/shop-designs/<zufällig>.png`), SHA-256, eigener
Zufallsschlüssel (256 Bit), Maße, Anker, Farbe, `rules_hash`, `purpose` (`test` oder `order`), `last_used_at`.
Öffentlich wie die Designs: `GET /api/shop/print-files/<public_id>/gamertag-<prüfsumme16>.png` (Name ohne Gamertag).

- **Testdateien** (nur Finanzen, erfundene Namen) werden geteilt: je Prüfsumme eine Zeile (eindeutig `purpose` +
  `sha256` für `purpose = "test"`), sie behält ihre Adresse. Kennung der Finanzen an der Zeile, kein Konto -
  Vereinsinhalt mit der 30-Tage-Regel unten.
- **Bestelldateien** werden **nie geteilt**: jede Bestellung bekommt ihre eigene Datei mit eigener Adresse, auch bei
  gleichem Namen - nie die einer anderen Bestellung oder einer Testdatei, und aus einer Testdatei wird nie eine
  Bestelldatei. Sie sind **personenbezogen** (das PNG zeigt den Namen): `user_id` ist Pflicht, dazu `order_id` und
  `order_item_id` (#1712 trägt sie ein). Auskunft: Eintrag `shop_gamertag_files` (ohne Schlüssel und Ablageort).
  **Kontolöschung** (`erase_for_user`): die Verknüpfung zum Konto geht; braucht kein offener Printful-Auftrag die
  Datei, ist die Adresse sofort aus (`public_disabled_at`, 404) und die Datei gelöscht (`file_deleted_at`). Braucht ein
  offener Auftrag (Bestellung mit `printful_order_id`, Stand nicht abgeschlossen - siehe
  [Bestellstatus](#bestellstatus-1716)) sie noch, bleibt sie nur dafür abrufbar (`erase_pending_at`); der Job
  `ops_retention` schaltet sie nach dem
  Abschluss ab und löscht sie (`complete_pending_erasures`). Die Zeile bleibt ohne Konto mit den Maßen der Leinwand -
  seit #2150 ohne Prüfsumme, Dateigröße, Textbreite und -höhe (`CONTENT_FIELDS`), aus denen sich der Name
  zurückrechnen ließe.

**Einfrieren (für #1712/#1713):** `store(db, name, purpose="order", user_id=…, order_id=…, order_item_id=…,
color_key=…)` prüft, rendert und legt ab; `frozen_for_order(row, name)` liefert, was die Position einfriert: den
bestätigten Namen und Datei-Kennung, Prüfsumme, `rules_hash`, Maße, Anker, Farbe, Platzierung. Spätere Regeln erzeugen
neue Dateien; die eingefrorene bleibt liegen. `render` allein prüft den Wortfilter nicht und ist nicht für Aufrufe von
außen gedacht. Wer ein Gamertag-Feld sehen darf (nur Mitglieder, Produkte mit Gamertag), prüft die Bestellung selbst
(#1712).

**Größenlimit:** Vorschau und Testdatei nehmen höchstens 8 KB, Regeln 32 KB - geprüft am Eingang
(`services/body_limits.py`, `shop_gamertag.body_limits`), bevor Pydantic etwas liest; nginx begrenzt
`/api/admin/shop/gamertag/` auf 40 KB.

**Vorbelegung aus der Mitgliederakte:** `prefill_from_member_file(db, user)` liest den Gamertag aus dem
Website-Profil (Feld laut Zuordnung Dolibarr → Funktionen, `directory_field_map`) - nur mit bestätigter Zuordnung
bzw. Bindung. Antwortet Dolibarr nicht, kommt der zuletzt vom Abgleich übernommene Stand aus `club_member_profiles`
mit Datum (`source = "last_known"`, Hinweis für den Käufer). Ergebnis mit `valid`/`problem` nach den Regeln. Der
Shop **schreibt nie nach Dolibarr** zurück; eine Änderung gilt nur für die eine Bestellung.

**Aufbewahrung der Testdateien (nur Bericht):** `shop_gamertag.retention_plan(db)` nennt Testdateien, die 30 Tage
niemand benutzt hat - sie dürften weg. Gelöscht wird nichts; Fristen für Bestelldateien ohne Kontolöschung regelt #1731.

| Route (alle `require_area("finance")`) | Zweck |
| --- | --- |
| `GET /api/admin/shop/gamertag` | Regeln, Schriften mit Lizenz, Leinwand und Anker, letzte Testdateien |
| `POST /api/admin/shop/gamertag/preview` | Vorschau (`text`, `color`): geprüft und gerendert, nichts abgelegt; je Konto gedrosselt wie die Vorschau des Aufbaus, darüber 429 (#1729) |
| `POST /api/admin/shop/gamertag/test-files` | Testdatei mit Prüfsumme und Adresse (mit Grund, Protokoll `shop.gamertag.file`); je Konto höchstens 20 in der Minute (#1729) |
| `PUT /api/admin/shop/gamertag/rules` | Regeln und Maße (mit Grund) |

## Testentwurf an Printful (#2062)

Code: `backend/services/shop_test_drafts.py`, Routen `backend/routes/shop_test_draft_routes.py`, Seite
`frontend/src/pages/admin/AdminShopTestDraftPage.jsx` (Verwaltung → Finanzen → Shop → Reiter **Testentwurf**). Ziel des
Obmanns: vor der ersten echten Bestellung in Printful selbst prüfen, ob Produkt, Variante (Größe, Farbe), Druckdateien an
der richtigen Position, Anschrift, `external_id` und Preise sauber übergeben werden - ohne dass etwas kostet.

**Ablauf** (die Seite führt Schritt für Schritt, mit Schrittleiste):

1. **Produkt** - jedes Produkt mit Printful-Produkt und angebotenen Varianten, auch Entwürfe (getestet wird vor dem
   Veröffentlichen); archivierte nicht.
2. **Variante** - erst Farbe, dann Größe. Was Printful nicht als lieferbar meldet, trägt ein Warnzeichen (Printful kann
   den Entwurf dann ablehnen).
3. **Test-Gamertag** - nur bei Produkten mit Gamertag-Feld, dort Pflicht; geprüft wie die echte Gamertag-Datei
   (`shop_gamertag.clean_text` und Wortfilter). Bitte erfundene Namen.
4. **Anschrift** - vorbelegt mit der Vereinsadresse aus den Rechtsangaben (Einstellungen → Rechtliches bzw. aus Dolibarr
   übernommen, `club_address`). Fehlt dort etwas, sagt die Seite es; die Felder sind im Formular änderbar. Geprüft wie eine
   Lieferanschrift, nur Österreich. Keine Anschrift von Mitgliedern.
5. **Vorschau** - erzeugt die Druckdateien über **denselben Weg wie eine Bestellung** (`shop_print_files.freeze_line`: je
   Fläche die geltende Grunddatei, mit Gamertag eine eigene Datei - keine Sonderlogik), baut den Auftrag und fragt Printful
   nach der Kostenschätzung (nur Land und PLZ). Bei Printful wird dabei **nichts angelegt**. Die Seite zeigt genau, was
   gesendet wird: Position mit Printful-Variante, `external_id` (`lsw-testentwurf-<Kennung>`), je Fläche Technik, Art der Datei
   (Grunddatei mit Version oder eigene mit Gamertag), Pixel, DPI, SHA-256 und Adresse, die Anschrift, die Kosten (Ware,
   Versand, Steuer, Gesamt), den Vergleich „Mitgliederpreis“ gegen „Printful brutto (Ware)“ samt „Katalog netto
   (Prüfwert)“ (Ampel, seit #2135 „prüfen“ nur bei starker Abweichung - mehr als 10 % und mehr als 1 € - beim
   Mitgliederpreis oder beim Katalog; zeigt etwa, ob die Fläche im Grundpreis stimmt) und „Mockup folgt (#1710)“. Ist
   das Produkt nicht bestellbar (etwa veraltete Druckdatei), nennt die
   Vorschau die Punkte der Vorab-Prüfung. Jede Änderung an der Eingabe verwirft die Vorschau.
6. **„Als Entwurf an Printful senden“** - sendet **genau den gespeicherten Rumpf** der Vorschau (`payload` =
   `printful_client.order_payload`; vor dem Senden wird er neu gebaut und muss gleich sein) über `create_draft` - also
   immer nur als Entwurf, nie bestätigt, nie bezahlt. Danach zeigt die Seite die Printful-Auftragsnummer, den Link ins
   Printful-Dashboard und das **Protokoll**: was gesendet wurde, was Printful zurückmeldet, und je Punkt eine Ampel -
   `ok`, `warn` (prüfen: Datei bei Printful noch nicht „ok“, Preis der Schätzung weicht vom Auftrag ab) oder `error`
   (falsch übergeben: andere `external_id`, kein Entwurf, andere Variante oder Menge, Fläche fehlt, zusätzliche Fläche,
   andere Datei oder Technik).
   **Design nicht bestätigt (#2196):** Nennt Printful zu einer Position gar keine Druckflächen, obwohl welche gesendet
   wurden, ist das ein Fehler, und über dem Abgleich steht eine eigene Warnung (`design_unconfirmed`, `role="alert"`).
   Das gilt auch für ältere Abgleiche, die diese Zeile noch als „prüfen“ gespeichert haben. Bis im Printful-Entwurf jede
   Fläche ihr Design zeigt, wird kein echter Auftrag bestätigt.
7. **„Entwurf bei Printful löschen“** - mit Bestätigung in der Seite, über `delete_draft` (nur im Stand Entwurf). Die
   eigenen Druckdateien der Vorschau gehen danach vom Netz; das Protokoll bleibt mit Prüfsummen. Ist der Auftrag in
   Printful schon weg (im Dashboard gelöscht), gilt er als gelöscht. Ist er **kein Entwurf mehr** (jemand hat im Dashboard
   bestätigt), antwortet die Website mit 409 und löscht oder storniert nichts - dann sofort in Printful prüfen. Löschen geht
   auch, wenn der Shop inzwischen wieder auf „Aus“ steht - dafür reicht ein lesbarer Schlüssel
   (`shop_config.require_printful_key`, Adapter `delete_draft(…, test_draft=True)`: nur Aufträge mit external_id
   `lsw-testentwurf-…`, sonst `not_test_draft`). Für echte Bestellungen bleibt es bei der Stufe. Ein hängendes „wird
   gelöscht“ übernimmt der nächste Klick nach `SHOP_TEST_DRAFT_DELETING_SECONDS`.

**Regeln:**

- **Kein Bestätigen** aus der Testansicht: keine Funktion, keine Route, unbekannte Felder (etwa `confirm`) lehnt die
  Route ab. Zusätzlich lehnt `printful_client.confirm_order` jeden Auftrag aus `shop_test_drafts` und jede external_id mit
  `lsw-testentwurf-` ab (`test_draft`) - auch über einen späteren Weg (#1718) und ohne Protokollzeile. Bestätigen bleibt
  hinter dem Notschalter.
- **Zugang:** Bereich Finanzen mit Zwei-Faktor (`require_area("finance")`, Regel 3), Stufe ab „Nur Admins (Test)“ und
  lesbarer Printful-Schlüssel (`shop_config.require_printful_drafts`, sonst 409). Der **Notschalter** spielt keine Rolle:
  Entwürfe gehen auch, wenn er aus ist - sie kosten nichts.
- **Eigene Art `test_draft`** in der Sammlung `shop_test_drafts` - keine Bestellung: nicht in `shop_orders`, nicht im
  Umsatz, nicht in Rechnungen, nicht in Dolibarr, nicht in Statistiken. Protokoll der Adminaktionen:
  `shop.test_draft.send`, `shop.test_draft.delete` (ohne Anschrift und Gamertag).
- **Keine Mitgliederdaten:** nur die Vereinsadresse und Test-Gamertags. Der Gamertag steht nie als Text in der Zeile oder
  im Protokoll - nur in der Druckdatei; die Datei hängt am Konto der Person aus den Finanzen (wie eine Bestelldatei,
  `shop_print_files` mit `purpose = "order"` und `order_id` = Testentwurf). Druckt das Produkt die Vereinsnummer
  (#2150), kommt die **Beispielnummer** hinein (`shop_print_files.sample_number`: höchste Wunschnummer, Vorgabe 99) -
  nie die Nummer eines Mitglieds; die Seite sagt das bei Schritt 3, die Zeile trägt `with_number`.
- **Doppelklick und gleichzeitige Klicks:** die Seite schickt je Vorschau einen Idempotenzschlüssel. Derselbe Schlüssel
  noch einmal liefert dasselbe Ergebnis; der Stand wechselt nur bedingt von `preview` auf `sending` - ein zweiter Klick
  bekommt 409. Lehnt Printful eindeutig ab (der Claim des Adapters steht auf „failed“), steht der Testentwurf wieder auf
  `preview` mit Ursache; die Seite holt den Stand neu und zeigt sie an der Vorschau.
- **Unklarer Ausgang** (Zeitüberschreitung oder 5xx beim Anlegen, Abbruch beim Nachlesen danach - Printful hat den Entwurf
  vielleicht angelegt): Stand `unclear` mit `send_attempted_at`. So ein Testentwurf wird **nie verworfen** - weder von einer
  neuen Vorschau noch vom Ablauf - und blockiert die Obergrenze nicht. „Erneut senden / nachsehen“ schickt denselben,
  eingefrorenen Rumpf; der Claim des Adapters findet einen schon angelegten Auftrag über die `external_id`, statt einen
  zweiten anzulegen (nach seiner Schonfrist von 60 s). Ebenso ein hängendes `sending` nach
  `SHOP_TEST_DRAFT_SENDING_SECONDS`. Verworfen wird eine Vorschau nur, solange sie noch `preview` ist und der Adapter keinen
  offenen Claim für ihre `external_id` hat - erst die Zeile, dann die Dateien; sonst 409.
- **Offenen Ausgang aufräumen:** „Löschen“ geht auch bei `unclear` (und hängendem Senden) - ohne erneutes Senden, also
  auch bei Stufe „Aus“ oder wenn eine Druckdatei schon vom Netz ist; es reicht ein lesbarer Schlüssel. Der Server sieht über
  `@external_id` bei Printful nach: gefunden, kommt die Nummer ins Protokoll und der Entwurf wird als Testentwurf gelöscht;
  nicht gefunden und der letzte Versuch liegt länger als `SHOP_TEST_DRAFT_UNCLEAR_GRACE_SECONDS` (Vorgabe 600) zurück,
  gilt er als nie angelegt (gelöscht vermerkt, Dateien und Merkposten des Adapters weg); ist der Versuch frischer, 409
  („Printful zeigt diesen Entwurf noch nicht …“). Scheitert das Nachsehen, bleibt er `unclear`.
- **Fehlertexte** sind feste Sätze (Ursache aus der Tabelle des Adapters) - nie ein Stacktrace, nie, was Printful intern
  sagt; die gekürzte, maskierte Begründung von Printful steht nur im Protokoll des Testentwurfs (`last_error`).
- **Öffentliche Adresse:** Printful holt die Druckdateien selbst - die Website braucht eine https-Adresse
  (`PUBLIC_BACKEND_URL`, `PUBLIC_BASE_URL` oder `FRONTEND_URL`), sonst lehnt die Vorschau mit Hinweis ab.
- **Aufräumen:** eine neue Vorschau verwirft die alten, nie gesendeten Vorschauen derselben Person samt Dateien, ebenso
  abgelaufene aller Personen.

**Einstellbar** (Umgebung, Vorgabe in Klammern): `SHOP_TEST_DRAFT_PREVIEW_LIMIT` (20) Vorschauen und
`SHOP_TEST_DRAFT_SEND_LIMIT` (5) Sende- bzw. Löschaufrufe je Konto im Fenster `SHOP_TEST_DRAFT_WINDOW_SECONDS` (60 s),
darüber 429; `SHOP_TEST_DRAFT_PREVIEW_MINUTES` (60) - so lange darf eine Vorschau gesendet werden;
`SHOP_TEST_DRAFT_MAX_OPEN` (5) - so viele Testentwürfe dürfen gleichzeitig bei Printful liegen;
`SHOP_TEST_DRAFT_SENDING_SECONDS` (120) und `SHOP_TEST_DRAFT_DELETING_SECONDS` (120) - danach gilt ein Senden bzw.
Löschen als hängend; `SHOP_PRINTFUL_DASHBOARD_ORDER_URL` - Vorlage des Dashboard-Links mit
`{order_id}`, nur unter `https://www.printful.com/` (Vorgabe: Auftragsliste mit Suche nach der Nummer; bei der Abnahme
prüfen und bei Bedarf anpassen).

| Route (alle `require_area("finance")`) | Zweck |
| --- | --- |
| `GET /api/admin/shop/test-drafts` | Zugang, Produkte mit Varianten, Vereinsadresse, Regeln des Gamertags, Grenzen, gesendete Testentwürfe |
| `POST /api/admin/shop/test-drafts/preview` | Vorschau (`product_id`, `variant_id`, `gamertag`, `address`) - Druckdateien und Kostenschätzung, bei Printful nichts angelegt |
| `GET /api/admin/shop/test-drafts/{id}` | Ein Testentwurf mit Stand, letzter Ursache und Aktionen (`resend`, `delete`) |
| `POST /api/admin/shop/test-drafts/{id}/send` | Als Entwurf senden (`idempotency_key`) - auch „Erneut senden / nachsehen“ bei `unclear` |
| `POST /api/admin/shop/test-drafts/{id}/delete` | Entwurf bei Printful löschen (bzw. eine nie gesendete Vorschau verwerfen) |

Tests: `backend/tests/test_shop_test_drafts_unit.py` und `test_shop_test_drafts_flow.py` gegen den Vertrags-Fake (nie
echte Aufrufe), `frontend/src/pages/admin/AdminShopTestDraftPage.test.jsx`. Offen: die Mockups (#1710) - bis dahin zeigt
die Vorschau „Mockup folgt (#1710)“.

## Bruttopreise (#2135)

Code: `backend/services/shop_pricing.py`, angebunden in `shop_orders.place_order`, `shop_catalog_sync` (Abgleich),
`shop_products` (Schritt 4) und `shop_test_drafts` (Preisvergleich); Seiten `AdminShopProductsPage.jsx` (Schritt 4) und
`AdminShopPage.jsx` (Toleranz). Entscheidung des Obmanns vom 28.10.2026: **Mitglieder zahlen genau, was der Verein an
Printful zahlt** - und der Verein zahlt immer brutto. Abgerechnet wird über Dolibarr; bei Printful bestellt wird erst
nach dem Zahlungseingang.

**Quelle:** dieselbe wie beim Testentwurf - `estimate_costs` des Adapters (nur Land und PLZ, nie Name oder Straße).
`split` teilt die Antwort in Ware (Zwischensumme minus Rabatt), Versand, Zusatzkosten (was Printful im Gesamt mehr
rechnet, etwa Digitalisierung bei Stickerei), Steuer (`tax` plus `vat`) und Gesamt; der Gesamtbetrag von Printful zählt.
Passt die Antwort nicht zusammen (andere Währung, negative Teile), wird sie nie verwendet. `breakdown` verteilt die
Steuer auf Ware, Versand und Zusatzkosten und die Ware auf die Positionen - nach Menge × Ware netto aus der aktuellen
Schätzung der Variante, ohne Schätzung nach Menge × übernommenem Preis - mit der Methode der größten Reste, die Teile
ergeben immer genau den Gesamtbetrag. Maßgeblich für Zahlung und Rechnung (#1717) ist die **Zeilensumme** der Position;
der Einzelpreis ist gerundet. Beispiel aus #2135 (Testentwurf
„Vereinsmitgliedershirt Schwarz“): Ware 12,90 €, Versand 4,49 €, Steuer 3,48 €, gesamt 20,87 € → Ware brutto 15,48 €
(Steueranteil 2,58 €), Versand brutto 5,39 €.

**Je Variante (Anzeige):** die Schätzung für ein Stück nach Österreich an der Printful-Zuordnung (`gross_estimate`,
beim Abgleich erneuert, je Preisgruppe eine; Schritt 4 „Brutto bei Printful schätzen“). `display_price(config, product,
variant, mapping, buyer_kind=…)` liefert für Produktseite und Warenkorb (#1712) den Preis je Stück (brutto, öffentlich
plus Aufschlag), die Herkunft, das Versandbeispiel und den Hinweis **„zzgl. Versand, genauer Betrag an der Kasse“**.
Ohne aktuelle Schätzung gilt der übernommene Preis - gekennzeichnet: `stale` (es gab eine Schätzung, sie passt nicht mehr)
und `basis` (`brutto` oder `netto`, aus der Herkunft beim Übernehmen, `shop_variants.price_source`). Ein Katalogpreis
netto heißt nie brutto, sondern „Katalogpreis ohne Steuer - genauer Betrag an der Kasse“.

**Nie gemischt brutto und netto (Review):** War Brutto für eine Variante bekannt und die Schätzung passt nicht mehr zum
Einkauf, ist der erwartete Mitgliederpreis **unbekannt** (`stale`) - der Abgleich warnt mit „Schätzung veraltet - neu
schätzen“ statt still den Katalog netto vorzuschlagen, die Prüfung „Preis“ ist rot. „Preise übernehmen“ lehnt ab, sobald
das Produkt Schätzungen hat, aber eine angebotene Variante keine aktuelle: „erst Brutto bei Printful schätzen“. Nur ein
nie geschätztes Produkt übernimmt den Katalog netto.

**Dauer (Review):** Je Preisgruppe eine Schätzung (Aufgabe anlegen, Stand abfragen). Im Admin („Brutto bei Printful
schätzen“, „Mit Printful abgleichen“, Schritt 2) laufen höchstens vier gleichzeitig mit einem Zeitbudget von 40 s
(`shop_pricing.INTERACTIVE`) - so bleibt die Anfrage unter der Zeitgrenze des Proxys; was nicht fertig wird, bleibt
„offen“ und kommt beim nächsten Klick. Der tägliche Abgleich schätzt nacheinander mit 1 s Pause (`BACKGROUND`); das
gemeinsame Rate-Limit des Adapters (100 von 120 Aufrufen je Minute) lässt Luft für Schätzungen an der Kasse.

**An der Kasse (Vertrag für #1712/#1714):** `shop_orders.quote_cart(db, lines, provider=…, country=…, zip_code=…,
buyer_kind=…, user_id=…, shipping_estimate_cents=None)` nimmt die Positionen wie die Bestellung (Variante, Menge,
Gamertag, Haken `number_consent` - nie einen Preis), prüft sie **wie die Bestellung** (`_checked_line`: veröffentlicht,
aktiv, nicht gesperrt, lieferbar, Pflichtoptionen, Preis nicht unter dem Mindestpreis, Gamertag nur, wo erlaubt,
Vereinsnummer nur mit Berechtigung, vergebener Nummer und Einwilligung des Kontos `user_id`) und schätzt den ganzen
Warenkorb auf
**derselben Grundlage** (`shop_pricing.estimate_rows`: je Position die Grunddateien der Variante): `source`, je
Position `line_total_cents`, `items_cents`, `shipping_cents`, `fees_cents`, `tax_cents`, `markup_cents`,
`total_cents`, `shipping_source` und die Lieferzeit `delivery` (#1715, sonst `null`). Es entstehen keine Dateien. Ein Gamertag ändert den Preis nicht - `place_order` friert danach denselben
Betrag ein oder lehnt genauso ab. Ohne Printful derselbe Rückfall (übernommener Preis plus Versandschätzung bzw.
Ersatzpauschale; fehlt beides, keine Zahl).

**Bestellung:** `place_order(…, provider=PrintfulClient)` schätzt den ganzen Warenkorb für die Lieferanschrift auf
derselben Grundlage wie die Kasse (mehrere Artikel teilen sich den Versand, wie Printful rechnet) und friert ein:
`frozen.price_source = "printful_estimate"`, `printful_costs` (Ware, Versand, Zusatzkosten, Steuer, Gesamt,
Zeitpunkt, Land), `tax_shares`, Ware, Versand und Zusatzkosten brutto; je Position `gross` (netto, Steuer, brutto)
und die Zeilensumme. Gesamt = Printful gesamt plus Aufschlag (nur öffentlich). **Rückfall** (`price_source =
"fallback"`): ohne `provider`, wenn eine Position keine Grunddatei mit https-Adresse hat (alte Produkte, Produkte
nur mit Platzhaltern,
`PUBLIC_BACKEND_URL` fehlt) oder Printful nicht antwortet - dann der übernommene Preis und der Versand wie bisher.
Bestellungen ohne `price_source` sind älter als #2135 und behalten ihre Beträge.

**Vor dem Auslösen (Vertrag für #1718):** Den Schritt „Zahlungseingang → bei Printful auslösen“ gibt es noch nicht
(#1718, kein Dolibarr-Webhook für Shop-Bestellungen). Bereit steht das Tor davor:
`shop_orders.recheck_before_release(db, order_id, provider=…, actor_id=…)` (Rechnung in `shop_pricing.assess`) schätzt mit den eingefrorenen Druckdateien neu und
vergleicht mit dem Betrag, den der Verein an Printful erwartet (`printful_amount`: `printful_costs.total_cents`, sonst
Gesamt ohne Aufschlag).

| Ergebnis | Wann | Was passiert |
| --- | --- | --- |
| `release` | gleich, günstiger oder höchstens um die Toleranz teurer | auslösen; günstiger: die Differenz bleibt beim Verein (`club_keeps_cents`, keine Rückbuchung - Empfehlung Obmann), teurer: der Verein trägt sie (`club_bears_cents`) |
| `hold` | teurer als die Toleranz (`price_tolerance_cents`, Vorgabe 0,50 €) | Stand `price_changed` „Preis geändert“ - nichts geht hinaus, die Leitung entscheidet; eine weitere Prüfung fragt Printful nicht noch einmal |
| `retry` | Printful nicht erreichbar, Schätzung unbrauchbar | Stand bleibt, später erneut; an der Bestellung und als Ereignis `order.price_check_retry` |
| `blocked` | Druckdatei oder Printful-Variante fehlt, Printful lehnt die Daten ab | Stand bleibt - die Leitung muss nachsehen: an der Bestellung (`price_check.decision = blocked`) und als Ereignis `order.price_check_blocked` mit Grund |

**Atomar (Review):** Ausgelöst wird nur aus `placed`, `paid` oder `awaiting_release` (`RELEASABLE`; `placed` fällt mit
#1718 weg, sobald die Zahlung geprüft wird).
Gelesen werden Stand und Prüfzähler (`price_check_rev`); geschrieben wird mit `find_one_and_update` nur, wenn beide noch
gelten. Trifft das Update nichts (eine zweite Prüfung oder ein anderer Schritt war schneller), ist das Ergebnis nie
`release`, sondern `hold` mit „Der Stand der Bestellung hat sich während der Prüfung geändert“ - von zwei gleichzeitigen
Prüfungen löst höchstens eine aus.

**Vertrag für das Auslösen (#1718):** `release` heißt nur „darf ausgelöst werden“ - der Stand bleibt `placed` bzw.
`paid`. Eine zweite Prüfung **nach** einem `release` liefert darum wieder `release`. Das Auslösen selbst muss deshalb
**atomar** von `placed`/`paid` **mit dem erwarteten `price_check_rev`** (dem Zähler nach der eigenen Prüfung) in einen
neuen Stand wechseln (etwa „wird ausgelöst“), bevor es Printful bestätigt - als ein `find_one_and_update` mit Stand und
Zähler im Filter. Trifft das nichts, wird nicht bestätigt (jemand anderes war schneller oder hat neu geprüft).

**Stickerei mit Gamertag:** Die Prüfung vor dem Auslösen schätzt mit den eingefrorenen Dateien, also mit der eigenen
Datei samt Gamertag; Kasse und Bestellung schätzen mit den Grunddateien. Rechnet Printful für jeden Namen eine eigene
Digitalisierung (Zusatzkosten), fällt die Prüfung teurer aus als eingefroren. Vor dem ersten Stickprodukt mit Gamertag
darum per Testentwurf (#2062) prüfen, ob die Schätzung Zusatzkosten nennt - und die Toleranz bzw. den Preis danach
richten.

Jede Prüfung steht an der Bestellung (`price_check`: Zeitpunkt, Entscheidung, eingefroren, geschätzt, Differenz,
Toleranz, Teile) und als Ereignis (`order.price_checked`, `order.price_changed`, `order.price_check_retry`,
`order.price_check_blocked`, ohne Anschrift). Die eingefrorenen Beträge ändern sich nie. Wie die Leitung eine
angehaltene Bestellung freigibt oder storniert: Bestellübersicht (#1723) – „Zum neuen Preis freigeben“, „Zurück zur
Zahlung“ oder „Stornieren“; das Auslösen bei Printful kommt mit #1718.

**Rechnung (Vertrag für #1717):** `shop_pricing.invoice_lines(order, items, show_tax=False)` liefert die Positionen mit den
eingefrorenen Beträgen: Ware je Artikel (Menge, Zeilensumme, Einzelpreis nur wenn glatt teilbar), Versand,
Zusatzkosten (nur wenn größer 0). Bis #1701 „Steuer geklärt“ entschieden hat, **brutto ohne eigenen Steuerausweis**
(`show_tax=False`). Mit `show_tax=True` stehen Ware, Versand und Zusatzkosten netto und eine Zeile „Steuer laut
Printful“ dabei - nur bei Bestellungen mit Schätzung. Die Summe ist immer genau der eingefrorene Gesamtbetrag. Der
öffentliche Aufschlag steckt in der Artikelzeile.

Tests: `backend/tests/test_shop_pricing_unit.py` (gegen den Vertrags-Fake: Kasse mit Schätzung, Einfrieren,
Idempotenz, Rückfall ohne Printful, Schätzung je Variante, Toleranz beim Auslösen, Rechnungspositionen),
`test_shop_products_flow.py` (Route und Einstellung), `AdminShopProductsPage.test.jsx`, `AdminShopPage.test.jsx`,
`AdminShopTestDraftPage.test.jsx` und `frontend/e2e/shop-prices-gross.spec.js` (390 und 1440 px).

## Vorab-Prüfung vor der Produktion (#1719)

Bevor eine Bestellung bei Printful kostenpflichtig bestätigt wird, prüft der Server mechanisch, ob Printful die
richtigen Dateien, Varianten, Anschrift und Beträge bekommt (`backend/services/shop_precheck.py`). Nicht zu verwechseln
mit der Prüfung vor dem Veröffentlichen eines Produkts (#1707).

| Regel | Fehler, wenn … | Warnung, wenn … |
| --- | --- | --- |
| `variant` | die eingefrorene Printful-Variante nicht mehr zur bestellten Variante passt oder Printful sie als nicht lieferbar meldet | die Lieferbarkeit unbekannt ist |
| `print_files` | eine Druckdatei fehlt, nicht zu dieser Position gehört (Bestelldatei: Bestellung, Position, Namens- und Nummerndatei; Grunddatei: Produkt, Fläche, Farbe), ihre Prüfsumme abweicht, die neu gerechnete Prüfsumme der Datei auf der Platte abweicht, eine Fläche, die das Produkt beim Bestellen hatte (`print_areas` an der Position), ohne Datei ist oder die Adresse abgeschaltet ist. Grunddateien vergleicht die Regel auch nach Größengruppe | – |
| `personal` | ein bestellter Gamertag bzw. eine Nummer keine eigene Datei genau dieser Position hat, oder eine Datei ohne bestellten Gamertag bzw. Nummer dabei ist | – |
| `address` | die Lieferanschrift unvollständig, gelöscht oder nicht in einem Versandland ist (Meldung ohne Anschrift) | – |
| `price` | Printful teurer schätzt als die Toleranz (`price_tolerance_cents`) oder die Bestellung nicht schätzbar ist | der Verein die Differenz innerhalb der Toleranz trägt, Printful nicht erreichbar ist oder kein Schlüssel hinterlegt ist |
| `printful_answer` | nach dem Anlegen des Entwurfs Kennung, Stand, Versandart, Varianten, Mengen, Produktoptionen, Flächen, Technik oder Datei abweichen, eine Datei bei Printful nicht „ok“ ist oder eine nicht gesendete Fläche dazukommt. Unbekannt (leerer Stand oder leere Versandart) gilt als Fehler; ohne gemeldete Fläche ist das Design nicht bestätigt (#2196). Technik-Endungen wie `_dtfilm` erkennt der Abgleich wie beim Testentwurf | – |

- **Ergebnis:** `passed` (bestanden), `warning` oder `failed`. Es steht an der Bestellung (`precheck`: Zeitpunkt,
  Ergebnis, Regeln) und als Ereignis `order.precheck` im Verlauf (Ergebnis, Anzahl je Stufe, fehlgeschlagene Regeln).
  Die Prüfung ist wiederholbar und ändert weder den Stand der Bestellung noch etwas bei Printful.
- **Für die Freigabe (#1718):** `shop_precheck.passed_recently(order)` gilt nur für ein bestandenes Ergebnis, das höchstens
  30 Minuten alt, nicht aus der Zukunft und **mit geprüfter Antwort von Printful** auf den Entwurf ist. Eine Warnung
  reicht nicht – dann prüft Finanzen von Hand. Eine Bestellung ohne Positionen besteht nie.
- **Route:** `POST /api/admin/shop/orders/{id}/precheck` (Finanzen, im Protokoll als `shop.order.precheck`). Mit lesbarem
  Printful-Schlüssel schätzt Printful neu (nur lesend). Die Einzelansicht `GET …/orders/{id}` liefert `precheck` und die
  Namen der Regeln.
- **Regel abschalten:** `PUT /api/admin/shop/precheck/rules/{regel}` mit `off` und Grund – nur der Superadmin, im
  Protokoll als `shop.precheck.rule`. Die Regel steht dann als `off` mit Grund im Ergebnis und blockiert nicht.
- Im Ergebnis stehen nie Anschrift, Gamertag oder Nummer.

## Webhooks und Reserveabgleich (#1720)

Printful meldet Änderungen an Aufträgen per Webhook. `POST /api/shop/printful/webhook` ist bewusst öffentlich (Regel 3,
`PUBLIC_ROUTE_INVENTORY.md`); die Sicherheitsgrenze ist die Signatur. Logik: `backend/services/shop_printful_webhooks.py`.

- **Einrichten:** Bei Printful (`POST /v2/webhooks`) die Adresse der Website und die Ereignisse eintragen; das zurückgegebene
  `secret_key` (Hex) im Admin hinterlegen: `PUT /api/admin/shop/config/printful-webhook-secret` (Bereich „System“ wie
  der Schlüssel; leer mit Grund entfernt es). Gespeichert verschlüsselt, angezeigt nur als Zustand
  (`config.printful_webhook`). Ohne Geheimnis antwortet die Route 503.
- **Schutz:** ohne gültige Signatur 401, kein Format 400, mehr als 64 KB 413 (nginx und Dienst), 120 Zustellungen je
  Adresse und Minute. Die Antwort nennt keine Daten; Logs nennen Typ und Bestellkennung, nie den Rumpf.
- **Zuordnung:** über `data.order.external_id` = `shop_orders.printful_external_id`. Jede Meldung steht als Ereignis
  `printful.<typ>` mit festem Schlüssel aus Typ, Auftrag, Sendung und Zeitpunkt im Verlauf – eine Wiederholung (Printful
  zählt `retries` hoch) ändert nichts und bekommt trotzdem 200. Das Ereignis wird erst geschrieben, wenn Sendung,
  Markierung und Stand gespeichert sind: bricht vorher etwas ab (500), wirkt Printfuls Wiederholung noch.

| Meldung | Stand | Markierung für Finanzen (`attention`) |
| --- | --- | --- |
| `order_updated` | nach `data.order.status`: `draft` → bei Printful angelegt, `pending` → bestätigt, `inprocess`/`partial` → in Produktion, `fulfilled` → versendet, `canceled` → storniert, `failed`/`onhold` → Fehler | – |
| `order_failed`, `order_put_hold`, `order_put_hold_approval` | Fehler | ja |
| `order_canceled` | storniert | – |
| `shipment_sent` / `shipment_delivered` / `shipment_returned` | versendet / zugestellt / Retoure | Retoure: ja |
| `order_refunded`, `shipment_out_of_stock`, `shipment_put_hold…` | – | ja |
| `order_created`, `order_remove_hold`, `shipment_canceled` | – (nur Verlauf) | – |
| alles andere (Katalog, Mockups) | wird nur protokolliert | – |

- **Reihenfolge:** Der Stand geht über die Statusmaschine (Quelle `printful`). Eine verspätete Meldung hinter dem
  aktuellen Stand ändert nichts. Liegt das Ziel auf dem Hauptweg voraus, aber nicht direkt erreichbar („zugestellt“
  vor „versendet“), geht es über die Zwischenstände. Einen nicht erlaubten Übergang vermerkt sie nur und markiert die
  Bestellung. Verliert ein Wechsel gegen eine gleichzeitige Meldung, wird er mit dem neuen Stand wiederholt.
- **Sendung:** `shipments` an der Bestellung – Kennung, Versanddienst, Sendungsnummer, Tracking-Link (nur `https://`),
  voraussichtliche Zustellung, je Paket eine Zeile. Versanddienst und voraussichtliche Zustellung stehen im
  Webhook-Schema von v2 nicht; bei echten Meldungen bleiben sie leer (Beispiele in
  `backend/tests/contracts/printful/webhooks/`). Nie eine Anschrift. Die Kontolöschung entfernt Sendungsnummer und
  Tracking-Link; spätere Meldungen speichern sie dann auch nicht mehr. Fehlt die Kennung, steht die Sendung unter
  `ohne-kennung`. Im Konto zeigt die Bestellseite (`/shop/bestellung/<id>`, `shipments` in `own_order`) je nicht
  stornierter Sendung Sendungsnummer, Tracking-Link (nur `https://`) und Versand- bzw. Zustelltag – ohne interne
  Kennung. Versanddienst und voraussichtliche Zustellung erscheinen nur, wenn Printful sie mitschickt (v2 tut das
  nicht); die Markierung zeigt die Bestellübersicht
  (#1723) als Schnellfilter „angehalten“ bzw. „Prüffall“.
- **Mehrere Pakete:** „zugestellt“ gilt für die Bestellung erst, wenn jede bekannte Sendung zugestellt ist und Printful
  den Auftrag nicht als `partial` meldet. Printful nennt die Zahl der Pakete vorab nicht: Kommt ein Paket erst nach der
  Zustellung aller früheren auf den Weg, steht die Bestellung schon auf „zugestellt“ – bewusst so festgehalten.
- **Stornierte Sendung:** `shipment_canceled` kennzeichnet die Sendung mit `canceled`; sie bleibt sichtbar, zählt
  für „zugestellt“ aber nicht mehr (auch nicht im Reserveabgleich) – die Ersatzsendung entscheidet.
- **Reserveabgleich:** Der tägliche Job `ops_retention` fragt mit lesbarem Schlüssel alle offenen Bestellungen mit
  Printful-Auftrag ab (`reconcile`, höchstens 200, die am längsten nicht geprüften zuerst – `printful_checked_at`) und
  führt den Stand nach; abgeschlossene Bestellungen fragt er nicht. Meldet Printful „fulfilled“ und sind alle
  gespeicherten Sendungen zugestellt, holt er „zugestellt“ nach.

## Benachrichtigungen (#1722)

Code: `backend/services/shop_notifications.py`, Jobs `shop_notices` (jede Minute) und `shop_payment_reminders` (stündlich
9 bis 20 Uhr Wiener Zeit). Thema in den Einstellungen: **Shop-Bestellungen** (`shop_orders`, in jeder Stufe per Push).

- **Postausgang:** Der Job liest neue Ereignisse (`shop_notifications.EVENT_KINDS`) der letzten 24 Stunden aus dem Verlauf
  und meldet je Ereignis genau einmal (Merker `notice_at` am Ereignis, vor dem Versand gesetzt). Ein Fehler im Versand
  hält nie einen Statuswechsel auf; ältere Ereignisse bleiben still. Kommt ein Stand ein zweites Mal (zweiter „Fehler“
  nach erneuter Freigabe, zweites „Preis geändert“), gibt es wieder eine Meldung.
- **Käufer** (Art `shop_order`, Link `/shop/bestellung/<id>`):

  | Schritt | Meldung | Mail |
  | --- | --- | --- |
  | bestellt | Bestellung eingegangen | Pflicht (`shop_order_notice`) |
  | bezahlt | Zahlung eingegangen | abbestellbar (`shop_order_update`) |
  | versendet | Deine Bestellung ist unterwegs | abbestellbar |
  | zugestellt | Bestellung zugestellt | – |
  | storniert / abgelaufen | Bestellung storniert / abgelaufen | Pflicht |

- **Rückfrage bei fehlenden Angaben** (Art `shop_order`, Pflicht-Mail): Finanzen löst sie in der Bestellansicht aus
  (Abschnitt „Rückfrage an den Käufer“, `POST /api/admin/shop/orders/{id}/query` mit `topic`, Protokoll
  `shop.order.query`). Anlässe mit festem Text (`shop_notifications.QUERY_TOPICS`): `address` (Anschrift
  unvollständig), `gamertag` (Gamertag nicht bestätigt), `printful_data` (Angaben für den Druck fehlen). Je Anlass
  höchstens einmal: Ereignis `order.query` mit Schlüssel `query:<Anlass>`, ein zweiter Versuch gibt 409. Nicht bei
  abgeschlossenen Bestellungen und nicht nach der Kontolöschung. Die Bestellseite des Käufers zeigt die Rückfragen
  (`queries`: Anlass, Text, Zeitpunkt – nicht, wer gefragt hat). Kein freier Text, damit nie eine Anschrift oder ein
  Name in Push oder Mail landet.
- **Finanzen** (Art `shop_finance`, Link `/admin/shop`; alle mit dem Bereich „Finanzen“ außer der Person, die den Schritt
  selbst gemacht hat): wartet auf Freigabe, Preis geändert, Fehler (angehalten oder abgelehnt), Retoure – ohne Mail.
- **Prüffälle an Finanzen** (ohne Mail), jeweils ohne Doppelmeldung:

  | Ereignis | Meldung | wann nicht |
  | --- | --- | --- |
  | `order.precheck` Fehler / Warnung | Vorab-Prüfung mit Fehler / mit Warnung | gleiches Ergebnis wie die Prüfung davor |
  | `order.price_check_blocked` | Preis nicht prüfbar | – („Preis geändert“ kommt schon über den Stand) |
  | `order.attention` | Prüffall (mit dem Grund der Markierung) | die Meldung setzt den Stand „Fehler“ oder „Retoure“ (`covered`) |

  `order.attention` schreiben die Webhooks bei jeder Markierung (#1720), je Meldung einmal; der tägliche
  Reserveabgleich je Stand von Printful und Version der Bestellung einmal – nicht jeden Tag neu.
- **Zahlungserinnerung** (Art `shop_payment_reminder`, Pflicht-Mail): an den Tagen aus `frozen.payment_rules.reminder_days`
  (Vorgabe 10 und 17; Finanzen stellt sie unter Shop → Einstellungen → „Zahlungserinnerungen“ ein, siehe
  [Einstellungen](#einstellungen-stufen-und-notschalter-1706)), gezählt ab dem Rechnungstag: dem spätesten aus wirksamem Zahlungsziel `due_on` minus
  `overdue_after_days`, Freigabe und Anlage des Belegs und Bestelltag. Ist das Ziel in Dolibarr kürzer (etwa ein von
  Hand freigegebener Beleg), kommt die Erinnerung so nie vor Freigabe + Stufe. Nur für Bestellungen „wartet auf Zahlung“ mit freigegebenem Beleg im Zahlungsstand offen,
  teilweise bezahlt oder überfällig. Keine Erinnerung bei offenem Prüffall oder wenn der Beleg seit mehr als 6 Stunden
  nicht gelesen wurde (Dolibarr nicht erreichbar). Je Bestellung und Stufe einmal (Ereignis `order.payment_reminder`
  mit Schlüssel `payment_reminder:<Tag>`); ist eine Stufe verpasst, kommt nur die jüngste. Bei Teilzahlung nennt der
  Text den offenen Rest ohne Betrag. Storniert wird nie automatisch.
- **Datenschutz:** Meldung, Push und Mail nennen nur die Bestellnummer `LSW-…` – nie Betrag, Anschrift oder Artikel.
  Discord ist kein Weg dafür.
- **Noch offen: „Guthaben bei Printful knapp“.** Weder der Auszug der Printful-API im Vertrag
  (`backend/tests/contracts/printful/openapi-v2-excerpt.json`) noch `printful_fake.py` kennen ein Guthaben, einen
  Kontostand oder einen Webhook dazu. Ohne Quelle wird nichts erfunden: Ob Printful das liefert (Billing, Webhook), klärt
  sich mit dem echten Konto in #1700.

## Betrieb und Wiederherstellung (#1730)

Code: `backend/services/shop_operations.py` (Merker, Sperre, Kennzahlen), `shop_restore.py` (Abgleich nach einer
Wiederherstellung, Kommandozeile), Prüfungen in
`backend/services/ops_checks.py`. Tests: `backend/tests/test_shop_operations_unit.py`.

### Checks

Unter **System → Betrieb & Logs → Checks** stehen neben „Shop“ (Stufe, Notschalter, Schlüssel, #1706) drei weitere
Prüfungen. Solange der Shop auf „Aus“ steht und es keine Bestellung gibt, sind sie grün. Rot meldet sich über den
vorhandenen Alarm „Auto-Check rot“ ([BETRIEB.md](BETRIEB.md#alarme-517)). Die Prüfungen nennen nur Zahlen je Stand –
keine Namen, Kennungen oder Anschriften.

| Prüfung | Grün | Gelb | Rot |
| --- | --- | --- | --- |
| **Shop-Bestellungen** | offene Freigaben (wartet auf Freigabe, Preis geändert) als Zahl | Sperre nach Wiederherstellung, Notschalter aus | eine Bestellung hängt (Tabelle unten) oder Sperre nach Wiederherstellung bei eingeschaltetem Notschalter |
| **Printful-Meldungen** | letzter Webhook-Eingang und letzter Reserveabgleich | Aufträge bei Printful offen und: über 72 h keine Meldung, Webhook nicht eingerichtet, Abgleich über 48 h alt oder mit gescheiterten Abfragen | – |
| **Mockup-Warteschlange** | wartend, bei Printful, gescheitert in 24 h | ältester Auftrag über 60 Minuten offen oder Fehlschläge in 24 h | – |

**Hängend** heißt: so lange im selben Stand (`status_changed_at`, sonst `created_at`) – `shop_operations.STUCK_AFTER_HOURS`:

| Stand | ab |
| --- | --- |
| bestellt, bezahlt, bei Printful angelegt | 24 h |
| Fehler | 48 h |
| wartet auf Freigabe, Preis geändert | 72 h |
| bestätigt | 7 Tage |
| in Produktion | 14 Tage |

„Wartet auf Zahlung“ hängt nie – dafür gibt es Erinnerungen und das Storno nach Frist. Der letzte Webhook-Eingang
(`settings/shop_printful_webhook_seen`) speichert nur Zeit und Typ einer gültig signierten Meldung, der letzte
Abgleich (`settings/shop_printful_reconcile_last`) Zeit und Zähler. **Guthaben bei Printful:** nicht abfragbar (siehe
[Benachrichtigungen](#benachrichtigungen-1722)) – die Prüfung fehlt bewusst, bis #1700 eine Quelle findet.

### Notfall: Notschalter

**Verwaltung → Finanzen → Shop → Einstellungen → „Bestellungen an Printful senden“** ausschalten (mit Grund). Ab sofort
geht nichts mehr hinaus, das Geld kostet: kein Bestätigen, kein Storno einer bestätigten Bestellung. Bestellen, Zahlen
und Entwürfe laufen weiter; bezahlte Bestellungen bleiben in „wartet auf Freigabe“. Wer die Stufe auf „Aus“ setzt,
schließt zusätzlich die Shop-Seiten. Wieder einschalten erst, wenn die Ursache behoben ist.

### Notfall: Printful fällt aus

- **Bestellungen warten:** Antwortet Printful nicht, scheitert das Anlegen oder Bestätigen vorübergehend
  (`FulfillmentTransient`); die Bestellung bleibt im Stand davor, nichts geht doppelt hinaus (Claims in
  `shop_printful_drafts`/`shop_printful_confirmations`, [Adapter](#printful-adapter-1705)). Ein unklarer Ausgang beim
  Bestätigen wird nur nachgelesen, nie blind wiederholt.
- **Versand und Lieferzeit:** Ohne Schätzung läuft die Kasse mit der Ersatzpauschale, ohne Lieferzeit weiter (#1715).
- **Käufer informiert:** Die Bestellseite zeigt den Stand („wartet auf Freigabe“). Dauert der Ausfall länger, schreibt
  Finanzen den betroffenen Käufern selbst (die festen Rückfragen passen dafür nicht); eine eigene Ausfall-Meldung gibt es
  nicht.
- **Danach:** Der tägliche Reserveabgleich holt verpasste Webhooks nach; sofort geht es mit
  `docker compose exec -T backend python -m services.shop_restore reconcile`. „Printful-Meldungen“ und
  „Shop-Bestellungen“ zeigen, was noch hängt.

### Nach einer Wiederherstellung: erst Abgleich, dann wieder bestätigen

Die wiederhergestellte Datenbank weiß nicht, was nach dem Backup bei Printful geschah – etwa eine Bestellung, die
inzwischen bestätigt ist, im Backup aber noch „bei Printful angelegt“ heißt. Ein zweites Bestätigen wäre eine
Doppelbestellung. Darum:

1. `scripts/restore.sh` setzt nach dem Manifest-Abgleich und vor dem Start des Backends die **Sperre**
   (`settings/shop_restore_guard`, `python -m services.shop_restore mark-restored`). Wer von Hand restauriert, setzt
   sie selbst, bevor das Backend startet.
2. Solange sie gilt, wirft `shop_config.require_printful_writes` `PrintfulWritesBlocked` – auch mit eingeschaltetem
   Notschalter. Auch **Entwürfe für echte Bestellungen** legt `printful_client.create_draft` dann nicht an
   (`PrintfulDraftsBlocked`): ein Claim aus der Zeit nach dem Backup fehlt der Datenbank, und ob Printful eine schon
   vergebene `external_id` ablehnt, ist nicht belegt. Testentwürfe (`lswtest-…`) laufen weiter. Webhooks kommen weiter
   an und führen den Stand nach.
3. **Abgleich:** `docker compose exec -T backend python -m services.shop_restore reconcile` (oder der tägliche Job
   `ops_retention`: bei aktiver Sperre derselbe Weg, als eigener Schritt, den ein Fehler beim Aufräumen davor nicht
   aufhält). Er fragt jede offene Bestellung mit Printful-Auftrag ab (bis 5000) und sucht für jede offene, bezahlte
   Bestellung ohne Printful-Nummer über die `external_id`, ob nach dem Backup ein Auftrag entstand (auch für Stände nach „bei Printful angelegt“: ein Webhook während der Sperre führt den
   Stand nach, trägt aber keine Nummer ein). Gefunden heißt: Stand nachführen, Nummer übernehmen, Markierung „Nach
   einer Wiederherstellung bei Printful gefunden“ für Finanzen. Der Stand läuft dabei den Weg, den die Bestellung nach
   dem Backup wirklich ging: aus „bezahlt“, „Preis geändert“ oder „Fehler“ über „wartet auf Freigabe“ und „bei Printful
   angelegt“ bis zu dem, was Printful meldet (etwa „bestätigt“ oder „in Produktion“). So bleibt keine offene Freigabe
   stehen, die jemand ein zweites Mal freigeben könnte. Geht der Weg nicht (etwa unbezahlt), bleibt der Stand und die
   Markierung nennt beides.
4. Nur ein Lauf **ohne einzige gescheiterte Abfrage** hebt die Sperre auf (Rückgabewert 0). Sonst bleibt sie (4) und
   der nächste Lauf versucht es wieder. Ohne lesbaren Schlüssel geht kein Abgleich (3). Kennt Printful einen Auftrag
   mit Nummer nicht mehr (etwa ein nach dem Backup gelöschter Entwurf), zählt das nicht als Fehler: Die Bestellung
   bekommt die Markierung „Printful kennt den Auftrag nicht mehr“, Finanzen klärt sie. Der tägliche Abgleich ohne
   Sperre zählt diesen Fall weiter als Fehler („Printful-Meldungen“ gelb).
5. Erst danach Markierungen in der Bestellübersicht prüfen und wieder freigeben. Ausdrücklich aufheben (etwa: neues
   Printful-Konto, nichts abzugleichen) nur mit Grund:
   `python -m services.shop_restore release --reason "…"`. `status` zeigt Sperre, letzten Webhook und Abgleich.

**Grenze: Bestellungen, die erst nach dem Backup entstanden,** fehlen nach dem Restore ganz in der Datenbank – der
Abgleich kann sie nicht finden. Liegt dazu ein Auftrag bei Printful, bleibt er verwaist, und die Zahlung ist keiner
Bestellung zugeordnet. Darum nach jedem Restore im Printful-Dashboard die Aufträge seit dem Backup-Zeitpunkt (Manifest)
durchsehen und mit den Zahlungseingängen beim Zahlungsanbieter vergleichen; Treffer ohne Bestellung klärt Finanzen von
Hand (Auftrag stornieren oder Käufer anschreiben). Nie aus dem Dashboard heraus bestätigen, solange das nicht geklärt ist.

Logs nennen dabei nur Zähler und Bestellkennungen über `log_safe`, nie Namen oder Anschriften.

## Vereins-T-Shirt beim Erstbeitritt (#2963)

Wer neu Mitglied wird, zahlt das Vereins-T-Shirt mit der ersten Beitragsrechnung. Das Vereinsmodul setzt dafür im
Eintrittsjahr eine eigene Zeile auf die Rechnung (Vereine #292, `oneoff` an der Mitgliedsart). Die Website bestellt das
Shirt dann über den Shop, **genau einmal je Mitglied** und **ohne Shop-Rechnung**. Code: `services/club_shirts.py`.

- **Schalter:** `settings.club_shirt` mit `enabled` (Standard **aus**, Einschalten nur mit Grund) und `product_id` (das
  Shirt-Produkt). Die Größen sind die aktiven Varianten mit Größe, je Größe die erste nach SKU. Einschalten bestellt
  nichts rückwirkend.
- **Antrag:** Hat die gewählte Mitgliedsart einen Zusatz und ist der Schalter an, liefert `GET /api/membership/apply/form`
  `club_shirt.sizes` und der Antrag nimmt `shirt_size` an. Die Größe steht am Antrag (`club_shirt`), dazu entsteht der
  Eintrag in `club_shirts` (Stand `waiting_payment`). Geliefert wird an die Antragsanschrift.
- **Erkennen** (Job `club_shirts`, alle 10 Minuten, je Lauf 50 Einträge reihum nach dem letzten Abgleich
  `checked_at`): die Rechnungen des Mitglieds über die bestätigte Verknüpfung. Offene Einträge kommen jeden Lauf dran,
  bestellte nur, solange ihre Bestellung noch nicht bei Printful liegt, und dann höchstens alle 6 Stunden.
  Ausgelöst wird nur, wenn die **früheste Beitragsrechnung** (`fee`, keine Gutschrift) am oder nach dem Antragstag
  (Wiener Tag) ausgestellt und voll bezahlt ist. Gibt es eine ältere Beitragsrechnung, ist es ein Wiedereintritt:
  dann kein Shirt.
- **Bestellung:** `place_order(..., internal=True, order_source="club", covered_by={kind: "membership_fee", invoice_ref,
  invoice_id, club_shirt_id})`, Versand 0 und fester Schlüssel `club-shirt-<eintrag>`. Danach geht sie mit Quelle
  `system` über „wartet auf Zahlung“ nach „bezahlt“. `shop_billing` legt für `UNBILLED_SOURCES` nie einen Beleg an. Die
  Käufer-Meldung lautet „Dein Vereins-T-Shirt ist bestellt“, ohne Hinweis auf eine Rechnung. An Printful geht sie über
  die Freigabe bezahlter Bestellungen (#1718).
- **Genau einmal:**
  - eindeutige Indizes `club_shirts.user_id` und `club_shirts.member_key` (ein zweites Konto desselben Mitglieds wird
    gestoppt)
  - ein Anspruch (`claim`, 5 Minuten) vor dem Bestellen
  - der feste Bestellschlüssel: Ein Abbruch zwischen Anlegen und Vermerken findet beim nächsten Lauf dieselbe
    Bestellung.
- **Randfälle:**
  - **Größe fehlt:** Der Eintrag steht auf `waiting_size`. Das Mitglied trägt die Größe nach
    (`PUT /api/membership/club-shirt/size`), dann wird sofort bestellt.
  - **Schalter aus bei Zahlung:** Es wird nur `paid_while_off` vermerkt, mit Hinweis. Finanzen bestellen einzeln von Hand.
  - **Rückzahlung** (erste Beitragsrechnung aufgegeben oder Beitrags-Gutschrift danach): Vor der Bestellung wird
    gestoppt. Nach der Bestellung wird storniert, solange nichts bei Printful liegt. Liegt die Bestellung schon bei
    Printful, prüft der Job nicht mehr: Eine spätere Rückzahlung klären Finanzen von Hand über die Bestellübersicht.
  - **Austritt:** nur ein Hinweis, denn das Shirt ist bezahlt. Er kommt bei bestellten Einträgen, solange die
    Bestellung noch nicht bei Printful liegt; offene Einträge eines Ausgetretenen zahlen nicht und bleiben offen.
- **Finanzen** (Bereich `finance`):
  - `GET /api/admin/shop/club-shirts`: Liste, Schalter, Größen
  - `PATCH …/config`
  - `POST …/{id}/action` mit `order` (auch ohne Zahlung oder bei ausgeschaltetem Schalter), `stop`, `resume` oder `size`.
    Ein Grund ist Pflicht bei `order` und `stop`, bei `resume` und `size` optional (Regel „Grund nur bei kritischen
    Schritten“, Entscheidung Obmann 27.10.2026).

  Alles geht ins Admin-Protokoll (`shop.club_shirt.*`).
- **Datenschutz:** `club_shirts` steht in der Auskunft (`club_shirt`) und wird mit dem Konto gelöscht. Die Bestellung
  bleibt wie jede Shop-Bestellung. Protokoll und Verlauf enthalten nie eine Anschrift.

## Rechtstexte (#1702, Entwurf)

**Stand: Entwurf.** Die Agenten haben die Texte geschrieben; der Verein lässt sie vor dem ersten Verkauf rechtlich
prüfen (Entscheidung Obmann). Das Issue bleibt offen, bis die Prüfung durch ist.

- **Quelle:** `backend/services/shop_legal.py` - eine Rechtsseite `shop` im Format von `services/site_texts.py`
  (Abschnitte aus Blöcken, dieselbe Darstellung wie Datenschutz und Impressum; gemeinsame Bausteine im Blatt-Modul
  `services/legal_blocks.py`, damit es keinen Import-Kreis gibt). `DRAFT = True` setzt „(Entwurf)“ in
  den Titel, einen Abschnitt „Entwurf“ an den Anfang und `draft: true` in die Antwort; `VERSION` ist die Fassung, die
  der Checkout (#1714) mit der Bestätigung speichert.
- **Inhalt:** Verkäufer (aus den öffentlichen Vereinsdaten), AGB (Vertragsschluss, personalisierte Artikel, Preise,
  Haftung, Recht), Zahlung (Überweisung vorab, Zahlungsziel 14 Tage, Erinnerung nach 10 und 17 Tagen, Storno nur von
  Hand), Versand (nur Österreich, Druck und Versand durch Printful), Widerruf (personalisierte Ware ausgenommen nach
  § 18 Abs. 1 Z 3 FAGG, sonst 14 Tage, mit Muster-Formular), Reklamation und Gewährleistung, Datenschutz im Shop.
- **Wo zu sehen:** nur im Admin unter Finanzen → Shop → Rechtstexte (`/admin/shop/rechtstexte`,
  `GET /api/admin/shop/legal`, Bereich Finanzen). Eine öffentliche Seite gibt es noch nicht.
- **Für den Checkout (#1714):** Die Shop-Seiten bekommen die öffentliche Adresse `/shop/bedingungen` (Route über
  `shop_access`, Ausnahme in Regel 3 von `scripts/check-code-patterns.py`). Sprungziele stehen in
  `shop_legal.ANCHORS`: `#agb`, `#zahlung`, `#versand`, `#widerruf`, `#gewaehrleistung`, `#datenschutz-shop`. Vor dem
  Absenden: Hinweis „Gamertag wird gedruckt“ und „personalisierte Ware ist vom Widerruf ausgenommen“ mit Link auf
  `#widerruf`, dazu ein aktiver Haken für die Bedingungen (Wortlaut vom Rechtsprüfer).
- **Datenschutzerklärung:** Ab der Stufe „Vereinsmitglieder“ (`shop_config.ORDER_STAGES`; „Öffentlich“ ohne Freigabe
  zählt als „Aus“) zeigt `/privacy` den Abschnitt „Datenschutz im Shop“ und nennt Printful unter den Empfängern
  (`privacy_facts.shop_orders`). Inhaltlich abgestimmt auf [DATA_PROTECTION.md](../DATA_PROTECTION.md) (Fristen der
  Druckdateien, wo welche Daten liegen, #1731).
  **Bis zur Rechtsprüfung die Stufe nicht über „Nur Admins (Test)“ stellen** - sonst steht der Entwurf öffentlich
  auf `/privacy`. Die Löschung der Druckdateien nach 90 Tagen, die der Text verspricht, setzt erst PR #2811 (#1731)
  um; er sollte vor oder mit diesem Stand gemergt sein.
- **Keine personenbezogenen Beispiele** in den Texten; das Muster-Formular hat nur leere Felder.

### Offene Punkte für die rechtliche Prüfung

Im Text stehen sie in eckigen Klammern („[offen: …]“):

1. Hinweis zur Umsatzsteuer - hängt an der steuerlichen Einordnung (#1701).
2. Schlichtungsstelle (etwa Internet Ombudsstelle) nennen oder nicht. Die EU-Plattform zur Online-Streitbeilegung ist
   eingestellt und wird darum nicht genannt.
3. Übliche Dauer für Herstellung und Versand als Richtwert.
4. Wer die Kosten trägt, wenn ein Paket wegen falscher Anschrift zurückkommt.
5. Ob Artikel, die erst nach der Bestellung gedruckt werden, auch ohne Personalisierung als Anfertigung gelten
   (dann gäbe es im Shop gar keinen Widerruf).
6. Rücksendeanschrift: Verein oder Printful.
7. Printful: Speicherdauer, Vertrag zur Auftragsverarbeitung und Grundlage für eine Übermittlung außerhalb der EU
   (#1700).
8. Wortlaut der Bestätigung im Checkout und Name des Knopfs („Zahlungspflichtig bestellen“).

Tests: `backend/tests/test_shop_legal_flow.py` (nur Finanzen, Entwurf, Anker, Inhalt, Datenschutz je Stufe),
`frontend/src/pages/admin/AdminShopLegalPage.test.jsx`.

## Printful-Adapter (#1705)

Code: `backend/services/shop_fulfillment.py` (austauschbare Schnittstelle `FulfillmentProvider`, Typen, Fehlerklassen)
und `backend/services/printful_client.py` (`PrintfulClient`, die Umsetzung für Printful). Vertrag:
`backend/tests/contracts/printful/` (Ausschnitt der OpenAPI-Beschreibung plus `manifest.json`), Fake:
`backend/tests/printful_fake.py`. Den Adapter rufen „Verbindung testen“, die Produktverwaltung (Katalog und
Abgleich, #1707/#1709) und der Testentwurf (#2062, Abschnitt oben).

**Version: Printful API v2** (`https://api.printful.com/v2/…`, Stand 27.10.2026 „Open Beta“, laut Printful für den
Betrieb freigegeben). Gründe:

- `POST /v2/orders` legt **immer** einen Entwurf an, bestätigt wird nur über `POST /v2/orders/{id}/confirmation`. In
  v1 entscheidet ein Abfrageparameter `confirm=true` beim Anlegen – genau die Falle, die ausgeschlossen sein soll.
- Nur v2 signiert Webhooks (HMAC-SHA256, Kopf `x-pf-webhook-signature`); v1 kennt keine Signatur.
- Katalog mit Druckflächen und Techniken, Preis und Lager je Verkaufsregion, Kostenschätzung als Aufgabe mit nur Land
  und PLZ, Mockup-Aufgaben und `Retry-After` sind in v2 beschrieben.
- Risiko: Beta. Ändert Printful etwas, scheitert zuerst der Vertrag (`manifest.json` nennt Quelle und Stand).

### Wege

| Funktion | Weg | Sperre | Wiederholt |
| --- | --- | --- | --- |
| `check_connection` | `GET /v2/stores` | – | nein (ein Aufruf) |
| `catalog_product` | `GET /v2/catalog-products/{id}` | – | ja |
| `catalog_products`, `catalog_categories` | `GET /v2/catalog-products` (seitenweise), `GET /v2/catalog-categories` (#2069, Produktsuche) | – | ja |
| `print_areas`, `mockup_templates` | `GET /v2/catalog-products/{id}/mockup-styles`, `…/mockup-templates` (#2069) | – | ja |
| `catalog_variants` | `GET /v2/catalog-products/{id}/catalog-variants`, `…/availability`, `GET /v2/catalog-variants/{id}/prices` | – | ja |
| `estimate_costs` | `POST /v2/order-estimation-tasks`, dann `GET /v2/order-estimation-tasks?id=` | – | Anlegen nein, Abfragen ja |
| `create_draft` | `GET /v2/orders/@{external_id}`, dann `POST /v2/orders` | Entwurf | nein |
| `get_order` | `GET /v2/orders/{id}` bzw. `@{external_id}`, `GET /v2/orders/{id}/order-items` | – | ja |
| `delete_draft` | `GET /v2/orders/{id}`, dann `DELETE /v2/orders/{id}` (nur Stand `draft`) | Entwurf | nein |
| `confirm_order` | `POST /v2/orders/{id}/confirmation` | Notschalter | nein |
| `add_file`, `get_file` | `POST /v2/files` (`role = printfile`, per https-Adresse), `GET /v2/files/{id}` | Entwurf (nur Anlegen) | Anlegen nein |
| `create_mockup_task`, `get_mockup_task` | `POST /v2/mockup-tasks`, `GET /v2/mockup-tasks?id=` | – | Anlegen nein |
| `verify_webhook_signature` | – (nur die Prüffunktion; die Route kommt mit #1720) | – | – |

**Sperren:** „Entwurf“ = `shop_config.require_printful_drafts` (Stufe ab „Nur Admins (Test)“, lesbarer Schlüssel), auch
bei ausgeschaltetem Notschalter – ein Entwurf wird nie produziert und nie bezahlt. „Notschalter“ =
`shop_config.require_printful_writes` (Schalter an, lesbarer Schlüssel).

**Bestätigen kann man beim Anlegen nicht:** `DraftOrder` hat kein Feld dafür, `create_draft` keinen Parameter, der
Rumpf (`order_payload`) besteht aus genau `external_id`, `shipping`, `recipient`, `order_items`, und die Anfrageschicht
verweigert den Weg `…/confirmation` außer aus `confirm_order`. Der Vertrag lehnt ein Feld `confirm` ab. Einen Auftrag
aus `shop_test_drafts` (#2062) lehnt `confirm_order` ab, bevor es Printful fragt (`FulfillmentInvalid` `test_draft`).

**Idempotenz beim Anlegen:** Vor dem Senden legt `create_draft` einen Claim in `shop_printful_drafts` an (eindeutiger
Index auf `external_id` = `lsw-<Bestellung>` aus `shop_orders`, bei Testentwürfen eine eigene). Nur wer den Insert
gewinnt, sucht über `@external_id` nach und sendet; ein zweiter Aufruf bekommt den Auftrag (Claim `created`) oder
`FulfillmentTransient` „läuft schon“ (`draft_in_progress`). Lehnt Printful mit 4xx ab, wird der Claim `failed` und die
`external_id` ist wieder frei. Ein Claim `sending` mit offenem Ausgang (Zeitüberschreitung, 5xx) wird nach 60 Sekunden
**erst nach einer Nachsuche** über `@external_id` und per bedingtem Update übernommen – gibt es den Auftrag, kommt er
zurück. Ein Claim `created`, dessen gespeicherte Nummer Printful nicht findet (404), wird nur übernommen, wenn
**alles** zutrifft: Abruf der Nummer `not_found`, Nachsuche über `@external_id` leer, und das letzte erfolgreiche
Lesen (`seen_at`, kein Rückfall auf `claimed_at`) liegt mit gültiger Zeit, nicht in der Zukunft, mehr als
**10 Minuten** zurück. Ein Claim `created` oder `deleting` ohne brauchbare Nummer wird nie übernommen:
`FulfillmentPermanent` `draft_claim_broken` („Entwurfs-Merkposten beschädigt – bitte in Printful prüfen“). Sonst
`FulfillmentTransient` `draft_unreadable` („Entwurf bei Printful gerade nicht lesbar – bitte gleich noch einmal“) –
ein kurz nicht lesbarer Auftrag (eventual consistency) führt so nie zu einem zweiten Entwurf. `delete_draft` setzt den
Claim erst auf `deleting`, löscht dann bei Printful und entfernt danach den Claim – die `external_id` ist sofort wieder
frei; lehnt Printful das Löschen ab, bleibt er `created`. Ein durch Abbruch hängender `deleting`-Claim braucht dieselbe
doppelte Prüfung (Nummer und `@external_id`), aber keine Schonfrist.

**Uhrzeiten:** Ein Claim gilt nur als „läuft noch“, solange sein Stempel jünger als die Frist ist **und** höchstens
60 Sekunden in der Zukunft liegt. Ein Stempel weiter in der Zukunft (vorgehende Uhr) gilt wie ein abgelaufener: beim
Anlegen erst nachsuchen, beim Bestätigen `unclear` – nie automatisch senden.

**Idempotenz beim Bestätigen:** Printful v2 kennt keinen Idempotenzschlüssel. `confirm_order` braucht einen eigenen
(8–128 Zeichen) und legt vor dem Senden einen Claim in `shop_printful_confirmations` an – eindeutig je Auftrag und je
Schlüssel; ein Schlüssel gehört zu genau einem Auftrag. Nur wer den Claim gewinnt, sendet, und nur, solange der
Auftrag ein Entwurf ist.

- **Eindeutige Ablehnung** (400, 409, 422): Claim frei, ein neuer Versuch darf senden.
- **Unklarer Ausgang** (Zeitüberschreitung, Netz, 5xx, 429, jede andere Antwort; ebenso ein Claim `sending`, der
  älter als fünf Minuten ist): Claim `unclear`, **kein automatisches erneutes Bestätigen**. Jeder weitere Aufruf liest
  nur nach: kein Entwurf mehr → bestätigt (Claim `confirmed`); weiter Entwurf → `FulfillmentPermanent`
  `confirm_unclear` („Bestätigung unklar – bitte in Printful prüfen“). Erneut senden nur ausdrücklich mit
  `force_after_review=True`, nachdem jemand in Printful nachgesehen hat – und nur einer übernimmt (bedingtes Update).
- Scheitert das Nachlesen vor dem Senden, ist nichts gesendet worden: der Claim wird wieder frei.

**Gegen Verwechslungen:** Produkt-, Varianten- und Auftragsnummer sind eigene Typen (`CatalogProductId`,
`CatalogVariantId`, `PrintfulOrderId`); eine bloße Zahl oder die falsche Nummer ist ein `TypeError`. Bestellt wird
immer eine **Variante** (`catalog_variant_id`), nie ein Produkt.

### Regeln

- Nur `https://api.printful.com`, keine Weiterleitungen (3xx ist ein Fehler), Zeitgrenze 15 s. Jede Methode baut ihren
  festen Weg; Nummern nur als Typ, `external_id` nur aus Buchstaben, Ziffern, `-` und `_`. Dateien und Druckflächen
  nur mit https-Adressen.
- **Rate-Limit:** Printful erlaubt 120 Aufrufe je Minute und Store. Der Adapter bleibt mit Luft darunter
  (`RATE_BUDGET_PER_MINUTE = 100` in jedem gleitenden 60-Sekunden-Fenster) und wartet sonst, statt in 429 zu laufen.
  Das Fenster gilt **prozessweit je Schlüssel** (alle Clients teilen es; jeder Aufruf reserviert seinen Platz, bevor er
  wartet). Das Backend läuft mit einem Uvicorn-Worker (`docker-entrypoint.py`, `--workers 1`); mehrere Abgleiche
  gleichzeitig verhindert zusätzlich eine MongoDB-Sperre (unten).
  `catalog_variants` braucht je Variante einen Preisaufruf; mit `price_for=(…)` holt es Preise nur für die angebotenen
  Varianten (`()` = keine) - ein Gildan 5000 hat Hunderte. Die Preisantwort liefert neben dem Preis je Technik den
  **Aufpreis je Druckfläche** (`placement_prices`, etwa Rückseite 5,25 €).
- Wiederholt wird nur Lesen: höchstens zweimal nach Zeitüberschreitung, Netzfehler, 429 oder 5xx (Pausen 1 s und 3 s).
  Bei 429 gilt `Retry-After` (Sekunden oder Datum); länger als 30 s wartet der Client nicht, sondern gibt den Wert im
  Fehler zurück (`retry_after`). Schreiben wird nie still wiederholt.
- Der Schlüssel steht nur im Kopf `Authorization: Bearer …`. Meldungen sind feste Sätze; was Printful zu einem
  Datenfehler sagt, steht gekürzt in `provider_detail` (Schlüssel entfernt, Mail-Adressen gekürzt). Logs nur über
  `log_safe`, mit Methode, Operation, Ursache und Status.
- Die Kostenschätzung sendet nur Land und PLZ, nie Name oder Straße.
- Schlüssel auf Kontoebene brauchen `X-PF-Store-Id` (`PrintfulClient(…, store_id=…)`); `from_db` setzt keinen –
  darum einen **Schlüssel für genau den Vereins-Store** anlegen.

### Fehlerklassen

| Klasse | Wann | Was tun |
| --- | --- | --- |
| `FulfillmentTransient` | Zeitüberschreitung, Netz, 429, 5xx, Schätzung noch nicht fertig, Entwurf oder Bestätigung läuft schon | später erneut versuchen (`retry_after`) |
| `FulfillmentPermanent` | 401, 403, 404, Weiterleitung, unerwartete Antwort, kein Schlüssel, Bestätigung unklar (`confirm_unclear`), Merkposten beschädigt (`draft_claim_broken`) | Admin informieren |
| `FulfillmentInvalid` | 400, 409, 422, gescheiterte Schätzung, kein Entwurf mehr, Schlüssel gehört zu anderem Auftrag | Bestellung blockieren |

Alle erben von `FulfillmentError` mit `kind`, `reason`, `status`, `retry_after` und `provider_detail`.

### Schlüssel bei Printful

Einen **privaten Schlüssel für den Vereins-Store** anlegen (Printful → Developers → Tokens), mit diesen Rechten:

| Recht (Scope) | Wofür |
| --- | --- |
| `orders` | Entwurf anlegen, lesen, löschen, bestätigen; Kostenschätzung |
| `file_library` | Druckdateien hinterlegen und lesen |
| `webhooks` | Webhooks einrichten (#1720) |
| – | Katalog: ohne eigenes Recht. Mockups: Printful nennt kein eigenes Recht – beim ersten echten Test mit `GET /v2/oauth-scopes` prüfen |

`sync_products` und `product_templates` braucht der Shop nicht. Ablaufdatum des Schlüssels im Kalender vormerken.

### Webhook-Signatur

`verify_webhook_signature(rumpf_bytes, kopf_x_pf_webhook_signature, secret_key_hex)`: HMAC-SHA256 über den
**unveränderten** Rumpf, Schlüssel = `secret_key` aus der Webhook-Einrichtung (Hex-Text, wird zu Bytes dekodiert),
Vergleich in konstanter Zeit. Fehlt etwas oder passt es nicht, ist das Ergebnis `False` – nie eine Ausnahme. Das
Geheimnis liegt verschlüsselt in den Shop-Einstellungen (#1720, Abschnitt [Webhooks](#webhooks-und-reserveabgleich-1720)).

### Tests

`backend/tests/test_printful_client_unit.py` gegen den Fake: Katalog, Schätzung, Entwurf (auch: Anlegen bestätigt
nie), Bestätigen mit Notschalter und Idempotenz, Dateien, Mockups, Signatur, jede Fehlerklasse, Wiederholen mit
`Retry-After`, kein Schlüssel in Fehlern und Logs, Aufpreis je Druckfläche, Preise nur für gewählte Varianten und das
Rate-Limit. Produktverwaltung und Abgleich: `test_shop_products_unit.py` und `test_shop_products_flow.py`, ebenfalls
gegen den Fake. Es gibt **keine** echten Aufrufe an Printful. Die Abnahme gegen das
echte Printful (Entwurf und Schätzung anlegen, nicht bestätigen) macht der Obmann mit dem Testentwurf aus #2062
(Abschnitt „Testentwurf an Printful“). Die drei Stufen samt Ablauf stehen in
[Shop-Tests](entwicklung/shop-tests.md); `test_printful_contract_unit.py` hält Vertrag, Fake und Client zusammen.

