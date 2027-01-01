# Vereinsshop für den Vorstand

Der Vereinsshop verkauft Merchandise (Shirts, Hoodies, Accessoires) mit dem Löwen. Gedruckt und versendet
wird bei **Printful**, die Rechnung schreibt **Dolibarr**. Dieses Kapitel erklärt, wie der Vorstand den Shop
einrichtet, Produkte und Vorschauen prüft, Bestellungen verfolgt und storniert. Ohne Programmierkenntnisse.

Technik, Datenmodell und Statusmaschine stehen in [`docs/SHOP.md`](../SHOP.md), die Rechnungen in
[Abrechnung](../ABRECHNUNG.md), Dolibarr in [`docs/DOLIBARR.md`](../DOLIBARR.md).

Ein Produkt, das auf „Nur intern“ steht oder noch nicht veröffentlicht ist, sieht auf der Website niemand.

## 1. Überblick

| Was | Wo | Wer |
| --- | --- | --- |
| Einstellungen, Preise, Versand, Printful-Zugang, Notschalter | **Verwaltung → Finanzen → Shop** (`/admin/shop`) | Finanzen (mit Zwei-Faktor) |
| Produkte anlegen, prüfen, veröffentlichen | Shop → Reiter **Produkte** (`/admin/shop/products`) | Finanzen |
| Motive (Druckdateien) hochladen und prüfen | Shop → Reiter **Motive** (`/admin/shop/designs`) | Finanzen |
| Bestellungen ansehen, Notizen, Rückfragen, Storno | Shop → Reiter **Bestellungen** (`/admin/shop/orders`) | Finanzen |
| Gamertag-Regeln und Testdateien | Shop → Reiter **Gamertag** | Finanzen |
| Testentwurf an Printful (ohne Bestellung) | Shop → Reiter **Testentwurf** | Finanzen |
| Vorgaben für Positionen, Rechtstexte | Shop → Reiter **Vorgaben** bzw. **Rechtstexte** | Finanzen |
| Vereins-T-Shirt beim Beitritt | Shop → **Einstellungen**, Abschnitt Vereins-T-Shirt | Finanzen |
| Printful-Zugang hinterlegen | Shop → **Einstellungen**, Abschnitt **Printful-Zugang** | Club-Admin, Superadmin |

### Die Begriffe

- **Produkt**: ein Artikel im Shop, z. B. „Shirt schwarz“. Es hat Farben, Größen und Druckflächen.
- **Variante**: ein Produkt in einer Farbe und Größe. Nur angebotene Varianten sind bestellbar.
- **Motiv**: die Druckdatei des Vereins (Löwe, Logo). Ein Motiv gibt es für dunkle und für helle Shirts.
- **Druckfläche**: die Stelle am Shirt, z. B. Vorderseite, Rückseite, Ärmel.
- **Mockup**: die Vorschau, wie das fertige Shirt aussieht, erstellt von Printful.
- **Entwurf**: ein Produkt, das noch niemand sehen kann. Neue Produkte starten als Entwurf.
- **Notschalter**: schaltet das Senden an Printful aus. Bei „Aus“ geht nichts an Printful, Bestellungen warten.

## 2. Einrichten

Einmalig, in dieser Reihenfolge:

1. **Printful-Zugang**: Admin → Finanzen → Shop → Einstellungen → Abschnitt **Printful-Zugang** →
   **Neuen API-Schlüssel hinterlegen**. Den Printful-Token (mindestens 20 Zeichen) aus dem Printful-Konto ins
   Feld einfügen; er wird verschlüsselt gespeichert. Mit **Verbindung testen** prüft
   man, ob Printful antwortet. Der Test liest nur die Liste der Stores und schickt nie eine Bestellung.
   Den Schlüssel gehört nie in eine Nachricht, ein Ticket oder einen Screenshot.
   Vorher beim Club-Admin nachfragen, ob der Zugang schon hinterlegt ist.
2. **Preise und Versand** (Einstellungen → Abschnitt **Preise und Versand**):
   - *Öffentlicher Aufschlag je Artikel*: wird nur bei Käufen von Nicht-Mitgliedern aufgeschlagen. Hat ein
     Produkt einen eigenen Aufschlag, ersetzt der ihn.
   - *Ersatzpauschale Versand*: gilt, wenn Printful den Versand nicht schätzen kann. Ist sie leer, wird nicht
     bestellt.
   - *Mindestpreis je Artikel*: kein Verkaufspreis darunter, auch nicht 0 €.
   - *Toleranz bei Preisänderung*: schätzt Printful vor dem Auslösen teurer, geht die Bestellung nicht
     automatisch hinaus, sondern wartet auf die Entscheidung des Vorstands („Preis geändert“).
   - *Höchste Menge je Position* und *Warenkorb verfällt nach (Tagen)*.
   Mit **Preise speichern** übernehmen. Jede Änderung braucht einen Grund, der ins Protokoll kommt.
3. **Zahlungserinnerungen**: Erinnern nach wie vielen Tagen ab Rechnung. Die Rechtstexte nennen 10 und 17 Tage;
   wer die Tage ändert, passt die Rechtstexte mit an.
4. **Rechnungsangaben in Dolibarr**: Verwaltung → Finanzen → **Rechnungsangaben** → Feld **Zahlungsziel Shop**.
   Die Auswahl zeigt die Zahlungsbedingungen, die in Dolibarr angelegt sind (Vorgabe: 14 Tage wie an der Kasse).
   Ohne dieses Feld bleibt jede Shop-Rechnung Entwurf. Ein geändertes Zahlungsziel gilt für Rechnungen, die danach
   entstehen; schon geschriebene Rechnungen behalten ihr Ziel. Einzelheiten in [Abrechnung](../ABRECHNUNG.md),
   Abschnitt „Shop-Bestellungen“. Kulanzfrist und eine eigene Stornoregel für unbezahlte Bestellungen gibt es in
   dieser Fassung noch nicht: Eine unbezahlte Bestellung storniert nie von selbst, das macht der Vorstand von Hand
   (Kapitel 9).
5. **Steuer**: Erst klärt der Vorstand mit der Vereinsbuchhaltung schriftlich die Fragen aus
   [Abrechnung](../ABRECHNUNG.md), Abschnitt „Steuerliche Klärung des Shops“. Die Antwort trägt die Finanzen unter
   Einstellungen → Abschnitt **Steuerregeln** ein: Steuerprofil für Versand und Zusatzkosten, Pflichttext auf jeder
   Shop-Rechnung, Umsatzgrenze im Jahr. **Steuerregeln speichern** (mit Grund). Der Kassier bestätigt unter Finanzen →
   Rechnungsangaben **Steuersätze geprüft**. Erst dann setzt der Superadmin **Steuer als geklärt freigeben** – vorher
   lehnt die Seite das mit Hinweis ab. Ohne diese Freigabe bleibt „Öffentlich“ gesperrt. Neue Regeln gelten nur für
   neue Bestellungen. Erreicht der Shop-Umsatz eines Jahres 90 % der Grenze, steht oben auf der Seite eine Warnung;
   dann mit der Buchhaltung reden.

   ![Abschnitt „Steuerregeln“ mit Beispielwerten, Grund und Knopf zum Speichern](bilder/shop-steuerregeln.png)

   Im Bild stehen nur Platzhalter. Welches Profil, welcher Text und welche Grenze gelten, sagt die Antwort der
   Buchhaltung.
6. **Notschalter**: Er steht auf „Aus“, bis der Printful-Zugang hinterlegt ist. Solange er aus ist, geht keine
   Bestellung an Printful. Empfehlung: erst einschalten, wenn Zugang und Preise geprüft sind.

> Der Shop ist fertig eingerichtet, sobald Printful, Preise und Steuer geklärt sind und mindestens ein Produkt
> veröffentlicht ist. Vorher bitte nichts öffentlich schalten.

## 3. Produkt anlegen

Der Ablauf hat fünf Schritte. Sie sind im Produkt nummeriert und bauen aufeinander auf.

1. **Bei Printful laden**: Shop → **Produkte** → unten **Neues Produkt**. Die Printful-Produktnummer eingeben
   (nur Ziffern). Mit **Bei Printful laden** holt die Website Bezeichnung, Farben und Größen.
   Der Titel darf nicht leer sein; er ist der Name im Shop.
2. **Farben und Größen wählen**: Man wählt nur die Farben und Größen, die verkauft werden. Ohne eine Farbe und
   eine Größe geht es nicht weiter („Bitte mindestens eine Farbe und eine Größe wählen“). Eine Farbe darf
   höchstens 40 Zeichen als Bezeichnung haben.
3. **Druckflächen und Motive**: Je Druckfläche wählt man das Motiv (siehe Kapitel 5). Die Vorschau zeigt, ob
   Maße und Druckdatei passen.
4. **Prüfen und veröffentlichen**: Die Prüfung listet die Punkte des Produkts. Alle müssen bestehen, auch die
   Mockup-Prüfung. Erst dann ist **Veröffentlichen** verfügbar. Veröffentlichen geht live; dafür ist der Grund Pflicht.
5. **Zurückziehen**: Ein veröffentlichtes Produkt lässt sich nur zurückziehen, um den Aufbau zu ändern.
   Erst danach ist der Aufschlag wieder änderbar.

### Sichtbarkeit

| Einstellung | Wer sieht das Produkt |
| --- | --- |
| **Nur intern** | niemand auf der Website (Vorstand, Test) |
| **Nur Mitglieder** | angemeldete Mitglieder |
| **Öffentlich** | alle mit Konto; Nicht-Mitglieder zahlen den öffentlichen Aufschlag |

Die Kasse verlangt in jedem Fall ein angemeldetes Konto.

### Wenn ein Produkt nicht veröffentlicht werden kann

| Meldung | Was tun |
| --- | --- |
| „Noch nicht veröffentlichbar: erst wenn alle Punkte bestanden sind“ | Den Punkt suchen, der nicht grün ist, und dort nachbessern |
| „Schätzung veraltet“ | Preise neu bei Printful laden lassen (Produktseite) |
| „Preis nicht prüfbar“ | Printful war nicht erreichbar; später erneut versuchen |
| „Archiviert: erst wieder als Entwurf öffnen“ | Archivierte Produkte kann man nur als Entwurf öffnen |

## 4. Vorschau prüfen

Bevor ein Produkt live geht, prüft der Vorstand die Vorschau selbst. Das ist der wichtigste Schritt.

- **Bilder und Mockups** (Produktseite im Admin): Man sieht das Shirt in jeder Farbe und Druckfläche.
  Ist ein Vorlagenbild von Printful nicht da, zeigt die Vorschau nur die Druckfläche; Maße und Druckdatei
  stimmen trotzdem.
- **Mit Gamertag**: Bei Produkten mit Gamertag sieht man die Vorschau mit einem Test-Gamertag. Der Test-Gamertag
  ist erfunden; er zeigt, wie der Druck aussieht, ohne echte Mitgliederdaten.
- **Erneut prüfen**: Nach einer Änderung an Motiv oder Größe die Vorschau frisch erzeugen lassen.
- **Testentwurf** (Reiter **Testentwurf**): Ein Entwurf geht an Printful, damit man das Ergebnis und die
  Kostenschätzung sieht. Er ist **keine Bestellung**. Mit **Entwurf löschen** verschwindet er wieder bei
  Printful. Die Kostenschätzung ist nur eine Schätzung.

> Für Vorschauen den Test-Gamertag verwenden, nie echte Namen von Mitgliedern.

### Fotos und Mockups verwalten

Im Produkt, Schritt 5 **Prüfen und veröffentlichen**, steht die Galerie:

1. **Fehlende Mockups erzeugen** lässt Printful die Vorschaubilder je Farbe rechnen; **Alle neu erzeugen** nach
   einer Änderung am Motiv. Das dauert ein paar Minuten, der Stand steht je Farbe dabei.
2. **Eigene Fotos** hochladen: PNG oder JPG, mindestens 480 Pixel breit. Ein Alt-Text (kurze Beschreibung des
   Bildes, 3 bis 200 Zeichen) ist Pflicht. Farbe und Ansicht wählen. Auf Fotos keine erkennbaren Personen ohne
   deren Einwilligung.
3. Jedes Bild einzeln **freigeben**; nur freigegebene Bilder sieht der Käufer. Ein freigegebenes Bild als
   **Titelbild** setzen, die Reihenfolge ordnen, falsche Bilder löschen. Höchstens 40 Bilder je Produkt.

Eine 3D- oder 360°-Ansicht gibt es nicht: Printful liefert nur feste Ansichten je Druckfläche. Warum, steht in
[`docs/SHOP.md`](../SHOP.md), Abschnitt „Mockups und Produktbilder“.

### Mit Printful abgleichen

Im Produkt holt **Mit Printful abgleichen** Lager und Einkaufspreise neu; dasselbe läuft jeden Morgen von selbst.
Was Printful nicht als lieferbar meldet, wird gesperrt und ist nicht bestellbar. Ein neuer Einkaufspreis erscheint als
Warnung; der Verkaufspreis ändert sich erst, wenn die Finanzen **Preise übernehmen**. Schon bestellte Bestellungen
behalten ihren Preis. Den Stand der Bestellungen bei Printful (in Produktion, versendet, zugestellt) gleicht die
Website über die Meldungen von Printful ab und einmal täglich zur Sicherheit; dafür muss niemand etwas tun.

## 5. Motive hochladen

Motive sind die Druckdateien. Sie liegen unter Shop → **Motive**.

1. **Datei hochladen**: Datei auf die Fläche ziehen oder klicken. Das Logo am besten als SVG.
2. **Fassung für dunkle und helle Shirts**: Dunkle Shirts brauchen die Hauptdatei. Für helle Shirts
   entsteht eine eigene Fassung. Man kann sie automatisch umfärben lassen („Automatisch umgefärbt“) oder
   eine eigene Datei hochladen („Für helle Shirts (eigene Datei)“).
3. **Paar-Prüfung**: Hell und dunkel werden gemeinsam geprüft. Der Status steht bei „Paar-Prüfung“.
   Bei „Bitte prüfen“ den Hinweis lesen, die Datei korrigieren und **Erneut prüfen**.
4. **Feste Shirtfarben** (optional): Ein Motiv kann auf bestimmten Farben fest festgelegt werden.

Eine Datei wird abgelehnt, wenn sie zu klein, zu wenig aufgelöst oder für die Druckfläche zu groß ist. Die
Meldung nennt die Maße; die Datei dann neu exportieren, nicht im Bild strecken.

## 6. Bestellungen

### Was der Kunde sieht

1. Produkt öffnen, Farbe und Größe wählen, **In den Warenkorb**.
2. **Zur Kasse**: Rechnungsanschrift eintragen. Soll an jemand anderen oder eine andere Adresse geliefert werden,
   den Haken **An eine andere Anschrift oder einen anderen Empfänger liefern** setzen und die Lieferanschrift
   eintragen (nur Österreich). Der Versand wird dann für die Lieferanschrift gerechnet, die Rechnung geht an die
   Rechnungsanschrift. **Bedingungen lesen** und akzeptieren.
3. **Zahlungspflichtig bestellen**. Der Gesamtbetrag mit Versand wird vorher berechnet.
4. Auf der Bestellseite steht **Jetzt überweisen**, mit Verwendungszweck und Betrag.

Bei Gamertag-Produkten muss der Kunde die Vorschau mit seinem Gamertag bestätigen, bevor er bestellen kann.

**Gamertag nur für diese Bestellung ändern:** Mitglieder finden im Feld ihren Gamertag aus dem Vereinsprofil als
Vorschlag. Sie dürfen ihn für diesen Artikel überschreiben, etwa für ein Geschenk. Das ändert nur diese Bestellung;
das Vereinsprofil und Dolibarr bleiben, wie sie sind. Den neuen Namen zeigt die Vorschau, der Kunde bestätigt ihn neu.

**Rechnungsanschrift:** Die Kasse übernimmt die Anschrift aus der Mitgliederakte in Dolibarr in dieser Fassung noch
nicht als Vorschlag; der Kunde trägt sie selbst ein. Die eingetragene Anschrift steht auf der Bestellung.

### Was der Vorstand tut

Die Bestellungen stehen unter Shop → **Bestellungen**. Schnellfilter:

| Filter | Bedeutung |
| --- | --- |
| **wartet auf Freigabe** | bezahlt; geht an Printful, sobald der Notschalter an ist |
| **Prüffall** | eine Vorab-Prüfung ist nicht bestanden oder der Preis hat sich geändert |
| **Fehler** | Printful hat die Bestellung abgelehnt oder es gab einen Fehler |
| **angehalten** | Printful hält die Bestellung (etwa wegen einer Adresse) |

Ablauf pro Bestellung:

1. **Stand lesen**: Stand, Zahlungsstand und Rechnung stehen oben. Der Verlauf zeigt jedes Ereignis mit Zeit.
2. **Vorab-Prüfung**: Zeigt, ob Produkt, Variante und Druckdatei noch stimmen.
3. **Rückfrage an den Käufer**: Bei Unklarheit mit Grund eine Frage schicken. Die Antwort kommt in den Verlauf.
   Notizen für den Verlauf dürfen keinen Namen und keine Anschrift enthalten.
4. **Erneut versuchen / Zurück zur Zahlung / Zum neuen Preis freigeben**: Nur bei Fehlern und geändertem Preis.
   Jeder Schritt braucht einen Grund.
5. **Bei Printful angelegt**: Die Bestellung liegt dann bei Printful. Ab dann läuft ein Storno nur über die
   Reklamation (siehe Kapitel 9).

Zur Produktion geht nur eine **bezahlte** Bestellung. Eine unbezahlte bleibt im Stand „wartet auf Zahlung“,
auch wenn sie freigegeben ist.

### Export für den Kassier

**CSV für den Kassier** exportiert die Bestellungen eines Zeitraums, mit Spalten wie Waren, Versand,
Gesamt und Rechnung.

### Trikot mit Name und Nummer

Trikots mit Name und Nummer sind nur für Mitglieder. Gedruckt wird die **Wunschnummer**, die sich das Mitglied unter
Einstellungen → Mitgliedschaft → Meine Nummer selbst ausgesucht hat (in Dolibarr als ergänzendes Attribut beim
Mitglied gespeichert, siehe [Verein](verein.md), Abschnitt 3.12). Im Produkt heißt diese Option „Vereinsnummer“.
Die **Mitgliedsnummer** des Vereins (die Nummer am Ausweis) wird nie gedruckt. Den Aufbau beschreibt
[`docs/SHOP.md`](../SHOP.md), Abschnitt „Trikot einrichten“. An der Kasse setzt das Mitglied je Trikot den Haken
für die Einwilligung; ohne Haken, ohne Nummer oder ohne Mitgliedschaft lehnt die Kasse ab. Die Nummer sehen nur das
Mitglied und die Finanzen, auf der Rechnung steht sie nie.

## 7. Vereinsbestellung (Vereins-T-Shirt)

Die Vereinsbestellung ist die Bestellung für Vereinsshirts, z. B. das Shirt beim Erstbeitritt.

1. Shop → **Einstellungen** → Abschnitt **Vereins-T-Shirt**: Schalter **Automatik einschalten**. Die Automatik
   bestellt beim Erstbeitritt das Shirt-Produkt.
2. Das Shirt-Produkt wird wie jedes Produkt angelegt (Kapitel 3) und mit mindestens einer aktiven Größe gespeichert.
3. Die Liste **Vereins-T-Shirts** zeigt jeden Antrag mit Größe. Mit **Größe ändern** oder **Bestellung öffnen**
   prüft man den Einzelfall.
4. **Automatik ausschalten** oder **Stoppen** beendet die Bestellungen. Schon bezahlte Shirts bestellt man in der
   Bestellübersicht von Hand: **Jetzt bestellen**.

## 8. Gewinn bestellen

Gewinn-Bestellungen (Quelle „Gewinn“) gibt es im Server schon, die Oberfläche dafür ist in dieser Fassung des
Handbuchs **noch nicht im Admin**. Bis sie da ist, kein Gewinn-Shirt über die Kasse oder den Testentwurf
auslösen; die Vorgehensweise dazu klärt der Vorstand.

## 9. Storno

1. Bestellung öffnen → **Stornieren**. Der Grund ist Pflicht und kommt ins Protokoll.
2. Vor dem Printful-Auftrag geht das Storno sofort. Die Bestellung wird **storniert** und schließt den
   Rechnungsauftrag in Dolibarr.
3. Gibt es schon einen Beleg (Rechnung), bleibt er stehen. Der Prüffall „Storniert, Beleg existiert“ erscheint.
   Mit dem Schalter „Gutschrift-Entwurf“ entsteht eine Gutschrift als Entwurf; sie wird in Dolibarr geprüft
   und freigegeben.
4. Ist bei Printful schon ein Auftrag da, ist das Storno nicht mehr über diese Übersicht möglich. Dann läuft
   es über die **Reklamation** bei Printful; die Meldung „Bei Printful besteht schon ein Auftrag“ sagt das.
5. Läuft eine Bestellung ab (Stand „abgelaufen“), passiert nichts automatisch. Nur ein ausdrücklich
   eingestelltes Storno schließt sie.

## 10. Kosten prüfen

Der Shop rechnet keine eigene Steuer. Er übernimmt den Bruttobetrag von Printful (Ware, Versand, Steuer für
das Lieferland) und friert ihn bei der Bestellung ein. Danach ändert sich der Betrag der Bestellung nicht mehr.

- **Ware**: Einkauf bei Printful plus Aufschlag. Im Produkt sieht man „Katalog netto“ und „Printful brutto“.
- **Versand AT (Beispiel)**: Der Versand nach Österreich wird als Beispiel angezeigt.
- **Aufschlag**: Der öffentliche Aufschlag steht unter den Bestellungen als Position „Aufschlag“. Mitglieder
  zahlen ihn nicht.
- **Rechnung**: Eine Rechnung je Bestellung in Dolibarr, mit Bruttobeträgen. Zeilen: je Artikel, Versand und
  Zusatzkosten Printful. Auf der Rechnung stehen **kein** Gamertag und **keine** Vereinsnummer.

So prüft man die Kosten: In der Bestellung „Beträge und Rechnung“ öffnen, die Summe mit Zeilen und
Printful-Schätzung vergleichen. Ergeben die Zeilen nicht den Betrag der Bestellung, entsteht kein Auftrag;
der Grund steht an der Bestellung. Dann von Hand abrechnen.

## 11. Testbestellung

So prüft eine Person aus dem Vorstand den ganzen Weg, ohne dass etwas produziert wird:

> **Achtung, echte Rechnungsnummer:** Die Rechnung bleibt nur dann ein Entwurf, wenn eines davon fehlt: Steuerprofil
> an Produkt und Versand, „Steuersätze geprüft“, die automatische Freigabe unter Rechnungsangaben oder das
> Zahlungsziel „Shop“. Ist alles gesetzt, gibt Dolibarr die Rechnung sofort frei – mit einer echten, fortlaufenden
> Nummer, die sich nicht mehr verwerfen lässt. Vor Schritt 3 deshalb mit dem Kassier klären: entweder unter
> Rechnungsangaben „Rechnungen gleich freigeben“ für die Dauer des Tests ausschalten (gilt für alle
> Vereinsrechnungen) oder die Rechnung danach per Gutschrift ausgleichen.

1. Stufe **Nur Admins (Test)**, Notschalter **aus**.
2. Ein veröffentlichtes Produkt öffnen, Farbe und Größe wählen, in den Warenkorb, zur Kasse (Kapitel 6).
3. **Zahlungspflichtig bestellen**. Unter Bestellungen steht die Bestellung mit „bestellt“ und kurz danach mit
   Rechnung (Entwurf in Dolibarr, solange die automatische Freigabe aus ist).
4. In der Bestellung **Beträge und Rechnung** öffnen und mit Kapitel 10 vergleichen. In Dolibarr die Rechnung ansehen:
   Zeilen, Pflichttext im Vermerk, kein Gamertag, keine Vereinsnummer.
5. Die Testbestellung **stornieren** (Kapitel 9). In Dolibarr einen Entwurf verwerfen; eine schon freigegebene
   Rechnung gleicht der Kassier per Gutschrift aus.

Eine echte Testbestellung mit Produktion bei Printful kostet Geld; sie läuft nur nach Absprache mit dem Betreiber
(Ablauf in [Shop-Tests](../entwicklung/shop-tests.md)).

## Wenn etwas nicht klappt

| Fehlerbild | Ursache | Lösung |
| --- | --- | --- |
| Bestellung bleibt bei „wartet auf Freigabe“ | Notschalter ist aus, oder Printful antwortet nicht | Einstellungen → Notschalter prüfen; Printful-Verbindung testen |
| „Erst den Printful-Schlüssel hinterlegen.“ | Kein Schlüssel gespeichert | Printful-Zugang hinterlegen (Club-Admin) |
| Shop-Rechnung bleibt Entwurf | Steuerprofil an Produkt oder Versand fehlt, „Steuersätze geprüft“ fehlt, automatische Freigabe aus oder kein Zahlungsziel „Shop“ | Steuerregeln und Produktprofil setzen; unter Rechnungsangaben Sätze bestätigen, Freigabe und Zahlungsziel einstellen |
| Vorschau lädt nicht | Printful antwortet langsam | Einen Moment warten, dann **Erneut prüfen** |
| Gamertag-Vorschau fehlt | Keine Vorschau bestätigt | Vorschau mit Gamertag erzeugen lassen; ohne Bestätigung nicht bestellbar |
| „Gerade nicht lieferbar“ | Variante ist gesperrt oder ohne Preis | Produkt im Admin prüfen; Printful-Verfügbarkeit neu laden |
| Bestellung im Stand „Preis geändert“ | Printful ist teurer geworden als die Toleranz | Zum neuen Preis freigeben oder zurück zur Zahlung |
| „Erst das Steuerprofil für Versand und Zusatzkosten setzen …“ | Steuerregeln noch leer | Steuerregeln nach der Antwort der Buchhaltung eintragen |
| „Erst unter Finanzen → Rechnungsangaben „Steuersätze geprüft“ bestätigen …“ | Sätze nicht bestätigt | Kassier bestätigt die Steuersätze unter Rechnungsangaben |
| Warnung „Umsatzgrenze …“ oben auf der Seite | Shop-Umsatz des Jahres nahe an oder über der Grenze der Buchhaltung | Mit der Vereinsbuchhaltung klären; die Warnung sperrt nichts |
| Kunde meldet: Mockup ist weg | Aufbewahrung der Vorschau abgelaufen | Maßgeblich ist die Druckdatei; die Vorschau neu erzeugen |

## Häufige Fragen

**Warum ist ein Produkt für Gäste nicht sichtbar?**
Es ist als „Nur intern“ oder „Nur Mitglieder“ gespeichert, oder es ist noch nicht veröffentlicht.

**Warum bekommt ein Nicht-Mitglied einen höheren Preis?**
Der öffentliche Aufschlag gilt nur für Nicht-Mitglieder. Ein eigener Aufschlag am Produkt ersetzt den
allgemeinen.

**Darf man die Adresse eines Kunden in eine Notiz schreiben?**
Nein. Notizen stehen im Verlauf und dürfen keinen Namen und keine Anschrift enthalten. Anschriften sieht nur
die Finanzen, und jeder Abruf steht im Protokoll.

**Was passiert nach dem Versand?**
Die Bestellung geht über „versendet“ zu „zugestellt“. Die Gamertag-Druckdateien werden dann nicht mehr gebraucht.
Retouren laufen über Printful.

**Wo steht, wer was ändern darf?**
In [Rollen](../ROLLEN.md). Shop-Änderungen braucht den Bereich Finanzen mit Zwei-Faktor.
