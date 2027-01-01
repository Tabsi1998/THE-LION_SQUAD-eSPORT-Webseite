# Abrechnung: Kosten an Events, Startgelder, Rechnungen aus Dolibarr

Für Vorstand und Kassier: Was die Website kann, was sie noch nicht kann, und was auf eurer
Seite eingerichtet sein muss. Fachlich ist das Epic #314 mit den Paketen #315–#322.

## Was heute geht (Abrechnung I, Teil 1 und 2; Abrechnung II)

**Ein Event kann etwas kosten.** Unter Admin → Events → Event bearbeiten gibt es den Abschnitt
„Kosten und Abrechnung“ – nur für Personen mit dem Bereich **Finanzen**. Dort steht zum Beispiel:

| Bezeichnung | Betrag | Preisbasis | wählbar |
| --- | --- | --- | --- |
| Kostenbeitrag inkl. Essen und Getränke | 20,00 € | je Person | nein |
| Event-Shirt | 15,00 € | je Anmeldung | ja |

- **je Person** zählt die buchende Person plus Begleitpersonen (eine Begleitperson → 40 €).
- **je Anmeldung** zählt einmal, egal wie viele kommen.
- **wählbar** heißt: Die Person setzt beim Anmelden einen Haken, sonst zählt es nicht. Mindestens
  eine Position ist Pflicht.
- **Leistung aus Dolibarr:** Habt ihr die Leistung schon in Dolibarr (z. B. „Kostenbeitrag 20,00
  brutto“), wählt ihr sie je Position aus der Liste – Bezeichnung, Betrag, Steuer und Nummer sind
  dann vorbelegt, und die Rechnungszeile zeigt auf diese Leistung. Die Website legt in Dolibarr
  keine eigenen Leistungen an. Mehrere Positionen können auf verschiedene Leistungen zeigen.
- Beträge sind ganze Cent. Es gibt keine Formeln und kein Rechnen mit Freitext.
- Bestehende Events bleiben kostenlos, bis jemand den Haken „Teilnahme kostet etwas“ setzt.

**Wer sich anmeldet, sieht den Preis vorher.** Positionen, wählbare Zusätze und die Summe stehen
im Anmeldeformular; der Knopf heißt „Verbindlich anmelden · 40,00 €“. Nach der Anmeldung steht
der Betrag bei der eigenen Anmeldung. Andere Teilnehmer sehen kein Geld.

**Der Preis ist eingefroren.** Bei der verbindlichen Anmeldung merkt sich die Website Positionen,
Menge und Summe (der „Snapshot“). Ändert ihr die Positionen später, gilt das nur für neue
Anmeldungen. Wer auf der Warteliste steht, zahlt noch nichts – der Preis entsteht erst beim
Nachrücken, mit den dann gültigen Positionen. Ändert die Verwaltung die Begleitpersonen einer
Anmeldung, bevor eine Rechnung entstanden ist, wird neu gerechnet.

**Jede kostenpflichtige Anmeldung wird ein Rechnungsauftrag.** Die Aufträge stehen unter
Admin → Finanzen mit ihrem Status:

| Status | Bedeutung | Was zu tun ist |
| --- | --- | --- |
| neu | gerade angelegt | nichts – der Job läuft alle zwei Minuten |
| wartet auf Schreibzugriff | Dolibarr ist nicht angebunden oder der Haken „Schreibzugriff“ fehlt | Haken setzen (siehe unten) |
| Zuordnung prüfen | in Dolibarr gibt es schon einen Geschäftspartner mit derselben E-Mail (z. B. Familie) | in der Finanzübersicht die Nummer eintragen und „Zuordnen“ – oder „Trotzdem neu anlegen“ |
| wartet auf Freigabe | Rechnungszeitpunkt „erst nach Freigabe“ | in der Finanzübersicht „Freigeben“ |
| Rechnung angelegt | Beleg in Dolibarr da – Nummer und Stand stehen dabei | Entwürfe in Dolibarr prüfen und freigeben; Zahlungen dort buchen |
| storniert | Anmeldung storniert, bevor eine Rechnung entstand | nichts |
| gescheitert | Dolibarr hat fünfmal nicht geantwortet | Text lesen, „Erneut versuchen“ |

Nichts davon geht verloren: Ein Auftrag bleibt stehen, bis die Voraussetzung da ist. „Jetzt
prüfen“ in der Finanzübersicht läuft sofort statt in zwei Minuten.

Je eingefrorenem Preis gibt es höchstens einen Auftrag, auch wenn eine Anmeldung doppelt oder gleichzeitig ankommt
(#1184). Bricht der Auftrag einer Turnier-Anmeldung nach dem Speichern ab, legt die nächste Anmeldung derselben Person
ihn nach – genau einmal.

**Was beim Anlegen passiert (Teil 2):**

1. **Geschäftspartner.** Mitglieder mit bestätigter Zuordnung bekommen den Geschäftspartner, der
   in Dolibarr am Mitglied hängt; fehlt er, legt die Website einen an und merkt sich die Nummer.
   Nicht-Mitglieder bekommen einen eigenen Kunden. Gibt es in Dolibarr schon jemanden mit
   derselben E-Mail, entscheidet die Finanzverwaltung („Zuordnung prüfen“) – nie die Website.
2. **Rechnung.** Positionen wie eingefroren, Menge, Steuerprofil; die Auftragskennung steht als
   externe Referenz am Beleg – so entsteht auch nach einem Abbruch nie eine zweite Rechnung.
   Neue Belege sind **Entwürfe** zur Prüfung in Dolibarr; mit dem Haken „Rechnungen gleich
   freigeben“ (Admin → Dolibarr) sind sie sofort freigegeben.
3. **Stand.** Alle zehn Minuten liest die Website Nummer, Freigabe und Zahlung nach. Bezahlt wird
   in Dolibarr gebucht – die Website zeigt es der Person an der Anmeldung und dem Kassier in der
   Finanzübersicht.

**Konditionen und Text auf dem Beleg (#370).** Jeder Beleg bekommt beim Anlegen Zahlungsziel,
Zahlungsart und Bankkonto aus Admin → Finanzübersicht → Rechnungsangaben (seit #1358; pflegt der Kassier). Die
Listen kommen aus Dolibarr (Vorschlag: 30 Tage, Banküberweisung; das Konto, wenn es nur eines
gibt). Darf der Website-Benutzer die Konten nicht lesen, tragt ihr die Nummer aus Dolibarr ein
(Adresszeile des Kontos, „id=…“). **Ohne alle drei bleibt jeder Beleg Entwurf**, auch wenn „gleich
freigeben“ an ist – der Haken lässt sich erst setzen, wenn die drei da sind.

Jede Rechnungszeile nennt den Vorgang, nicht nur die Leistung:

```
Kostenbeitrag – Essen und Getränke
Weihnachtsfeier am 12.12.2026 – 2 Personen (Paula Beispiel + 1 Begleitperson)
```

Beim Turnier: „Herbst-Cup am 02.10.2026 – Team [TLS] Lions, 5 Spieler“. In der Finanzübersicht
steht der Text bei jedem offenen Auftrag („Rechnungstext“), und ihr könnt einen **Zusatz**
ergänzen (z. B. „Tisch 4 reserviert“, „Menü vegetarisch“) – er kommt unter die erste Zeile und
in die öffentliche Notiz des Belegs. Sobald der Beleg existiert, wird der Text in Dolibarr
geändert, nicht mehr hier.

**Ein Turnier kann Startgeld kosten (Abrechnung II).** Unter Admin → Turniere → Turnier →
Bearbeiten gibt es den Abschnitt „Startgeld“ – wieder nur für den Bereich **Finanzen**, mit
denselben Positionen und Leistungen aus Dolibarr wie beim Event. Zwei Dinge sind anders:

- **je Spieler** zählt die Spieler des Turnier-Rosters, nicht die Mitglieder des Community-Teams.
  Solo ist eine Person. Ersatzspieler zählen nur mit dem Haken „Ersatzspieler zählen mit“. Steht
  bei der Freigabe noch kein Roster, gilt die Teamgröße des Turniers. **je Team** ist ein Betrag
  je Anmeldung, egal wie groß das Team ist.
- **Wer anmeldet, zahlt.** Solo die Person selbst; bei Teams die Teamleitung, die beim Anmelden
  den Haken „Ich übernehme das Startgeld für das Team (Rechnung an mich)“ setzt – ohne den Haken
  nimmt die Website die Anmeldung nicht an. Teamname und Team stehen als Bezug auf der Rechnung.
  Einzelrechnungen je Spieler gibt es nicht (das wäre eine eigene Stufe).

**Bezahlt wird erst mit der verbindlichen Teilnahme.** Warteliste und offene Freigabe kosten
nichts; der Preis entsteht, wenn die Anmeldung auf „freigegeben“ geht – mit den dann gültigen
Positionen, und wird dann eingefroren. Ablehnung, „nicht erschienen“ oder Abmeldung vor dem
Beleg schließen den Auftrag. Die Aufträge stehen in derselben Finanzübersicht wie die der Events
(Quelle „Startgeld <Turnier>“), der Rechnungsweg nach Dolibarr ist derselbe.

**Zurück nach Storno, die Rechnung gibt es schon (#2368).** Wie bei Events (siehe Prüffälle): Meldet sich
jemand nach der Abmeldung wieder an, rückt nach der Abmeldung von der Warteliste nach oder bestätigt die
Turnierleitung eine abgelehnte, ausgetretene oder „nicht erschienene“ Anmeldung wieder (auch über den Check-in),
entsteht kein zweiter Auftrag. Die Anmeldung trägt wieder den Preis und Stand der Rechnung, es öffnet sich der
Prüffall „Wieder angemeldet, Beleg gilt weiter“ (#2250) mit altem und neuem Betrag (Grund „Nach Storno selbst neu angemeldet“ –
auch wenn die Leitung eine selbst neu angemeldete Person von der Warteliste holt oder nach einer weggenommenen
Ablehnung bestätigt –, „Nach Storno von der
Warteliste nachgerückt“ oder „Anmeldung wieder aktiviert“). Die Abmeldung löscht die Turnier-Anmeldung; als
dieselbe Anmeldung zählt eine neue, wenn Turnier, zahlende Person und Team (Solo: keins) gleich sind. Meldet
ein **anderes Mitglied** das Team neu an – auch nach einer weggenommenen Ablehnung –, übernimmt es die Kosten
selbst: eigener Auftrag, die alte Rechnung bleibt storniert (Gutschrift an die Person, die sie bekommen hat).
Ist die alte Rechnung voll gutgeschrieben oder aufgegeben, gilt der aktuelle Preis mit eigenem Auftrag.
„Nicht erschienen“ schließt den Auftrag auf jedem Weg: über den Status, über den Check-in und wenn die Leitung
einen Ersatz für die Person einträgt. Kommt eine Anmeldung ohne Startgeld und ohne Kostenübernahme zurück (von
der Leitung eingetragen), entsteht dabei keine Rechnung.

**Startgeld vor Ort (#2869).** Im Abschnitt „Startgeld“ gibt es die **Zahlweise**: **Rechnung vorab** (wie bisher,
Vorgabe), **Vor Ort (bar oder Karte)** oder **Beides wählbar** (die Person wählt beim Anmelden). Wer vor Ort zahlt:

- Bei der verbindlichen Anmeldung wird der Preis eingefroren wie sonst, aber es entsteht **kein Auftrag und keine
  Rechnung**. Die Anmeldung steht auf „zahlt vor Ort“. Turnierseite, „Dein Stand“ (Web und App) und die Bestätigung
  „Du bist dabei“ sagen dann „beim Check-in vor Ort – bar oder mit Karte“ statt „Die Rechnung geht an dich“ (#2902).
- Beim Check-in tippt die Turnierleitung **Bar bezahlt** oder **Karte bezahlt** (Handbuch Turniere, Reiter „Check-in“).
  Erst daraus entsteht der Rechnungsauftrag. Der Rechnungs-Job legt in Dolibarr eine **Rechnung an die zahlende Person** an
  (Mitglieder: ihr Geschäftspartner; Nicht-Mitglieder aus der QR-Anmeldung: ein eigener Kunde, gleiche E-Mail → „Zuordnung
  prüfen“), **gibt sie sofort frei** und **bucht die Zahlung**: bar mit der Zahlungsart „Bar“ (LIQ) auf das **Kassakonto**,
  Karte mit „Kreditkarte“ (CB) auf das **Konto für Kartenzahlungen** (ohne Angabe das Bankkonto der Rechnungen). Belegdatum
  und Zahltag sind der Moment des Kassierens. Das PDF entsteht gleich mit; die Person bekommt „Deine Rechnung ist da – schon
  bezahlt, danke!“, wenn die Turnierleitung den Haken „Beleg per Mail“ nicht weggenommen hat.
- **Warum Rechnung plus Zahlung und kein Barverkauf je Tag:** So gibt es je Person einen eigenen, bezahlten Beleg mit
  Namen und PDF – derselbe Weg, den Finanzübersicht, Abgleich, Prüffälle und Erstattungen schon kennen. Ein Sammelbeleg
  wie bei der Getränke-Strichliste hätte keinen Beleg je Person.
- **Voraussetzungen** (Finanzübersicht → Rechnungsangaben): **Kassakonto (Startgeld bar)** – ein Dolibarr-Konto der Art
  „Kasse“ –, optional **Konto für Kartenzahlungen**, und **Steuersätze geprüft** (der Beleg wird ohne Prüfung freigegeben).
  Fehlt etwas, wartet der Auftrag mit Hinweis („wartet auf Schreibzugriff“) – das Geld ist vermerkt, nichts geht verloren.
  In Dolibarr müssen die Zahlungsarten „LIQ“ und „CB“ aktiv sein.
- **Genau einmal:** Jeder Versuch liest zuerst, was in Dolibarr schon da ist (Beleg über die externe Referenz, Freigabe,
  Zahlungen). Liegt schon eine (Teil-)Zahlung am Beleg, bucht die Website nichts dazu.
- **Zurücknehmen** (falsch getippt) geht, solange der Beleg noch nicht in Dolibarr liegt, der Rechnungs-Job nicht gerade
  daran bucht und die Kasse des Tages nicht abgeschlossen ist – danach nur über die Finanzübersicht (Gutschrift, Erstattung).
- **Abmeldung nach dem Kassieren** (auch Ablehnung oder „nicht erschienen“): Das Geld ist in der Kasse – der Auftrag bleibt
  und wird zum bezahlten Beleg, die Buchung ist als storniert vermerkt. Sobald der Beleg in Dolibarr liegt, steht der Prüffall
  „Storniert, Beleg existiert“ in der Finanzübersicht – dort wird erstattet (mit Schalter auch Gutschrift-Entwurf). „Deine
  Rechnung ist da“ geht dann nicht hinaus. Noch nicht bezahlt: die Abmeldung schließt das Startgeld wie bisher.
- **Wieder angemeldet nach dem Kassieren:** Dieselbe Person mit demselben Team bekommt dieselbe Anmeldung zurück – mit
  „bezahlt“ und Zahlart. Es wird nicht ein zweites Mal kassiert, es entsteht kein zweiter Beleg. Lag der Beleg schon in
  Dolibarr, gilt der Weg „Wieder angemeldet, Beleg gilt weiter“ (Prüffälle oben).
- **Auftrag hängt fest** („gescheitert“ nach fünf Fehlversuchen ohne Dolibarr, oder „wartet auf Freigabe“): Kassiert ist
  kassiert – Abmeldung, Rückkehr und Zurücknehmen laufen wie oben. Nach „Erneut versuchen“ entsteht der Beleg; bei einer
  Abmeldung kommt dann der Erstattungsfall.
- **Kassenabschluss:** je Turnier und Tag einmal, nach einer Rückfrage, mit Summen bar und Karte, dem gezählten Bargeld und
  dem Unterschied. Abschließen darf nur die Turnierleitung des Turniers (Rolle „Organisation“) oder die
  Vereinsverwaltung – kassieren und zurücknehmen dürfen alle Check-in-Rollen; wer kassiert hat, steht am Eintrag. Er steht im Protokoll; danach wird an diesem Tag weder kassiert noch zurückgenommen. Ein vergessener Tag
  lässt sich später nachholen (Auswahl „Tag“ in der Kasse).
- Ob für eure Barumsätze eine Registrierkasse nötig ist, klärt der Vorstand mit der Steuerberatung – die Website ersetzt
  keine Registrierkasse.

**Turnier im Event.** Hängt das Turnier an einem Event, dessen Kostenbeitrag das Startgeld schon
enthält, setzt ihr im Abschnitt „Startgeld“ den Haken „Im Eventbeitrag enthalten“ – dann zeigt
das Turnier kein Startgeld und es entsteht keine zweite Rechnung.

## Shop-Bestellungen (#1717)

**Jede Shop-Bestellung wird genau eine Rechnung.** Der Rechnungs-Job (alle zwei Minuten) legt zu jeder Bestellung im
Stand „bestellt“ oder „wartet auf Zahlung“, die noch keinen Auftrag hat, genau einen an (Quelle „Vereinsshop“ in der
Finanzübersicht, Filter „shop“). Ab dort gilt derselbe Weg wie bei Events: Geschäftspartner, Beleg mit externer
Referenz (nie doppelt, auch nach Ausfall oder verlorener Antwort), Stand und Zahlung nachlesen, Prüffälle.

- **Zeilen:** nach dem Vertrag aus #2135 (`shop_pricing.invoice_lines`, siehe `docs/SHOP.md`): je Artikel
  „Produkt - Farbe / Größe“ mit Menge (der Vereinsaufschlag öffentlicher Käufe steckt in dieser Zeile), „Versand“ und,
  wenn größer 0, „Zusatzkosten Printful“ - brutto, die Summe ist genau der Betrag der Bestellung. Darunter
  „Shop-Bestellung LSW-… am TT.MM.JJJJ“. **Kein Gamertag, keine Vereinsnummer** auf der Rechnung (Entscheidung Obmann,
  08.12.2026). Waren sind Zeilen vom Typ „Produkt“, Versand und Zusatzkosten Leistungen; es sind freie Zeilen, eigene
  Artikel in Dolibarr braucht es nicht.
- **Zahlungsziel:** eigenes Feld „Zahlungsziel Shop“ unter Finanzübersicht → Rechnungsangaben (Vorgabe 14 Tage wie an
  der Kasse). Event- und Turnierrechnungen behalten ihr Ziel. Ohne dieses Feld bleibt jede Shop-Rechnung Entwurf.
- **Steuer:** Artikelzeilen tragen das Steuerprofil des Produkts, Versand und Zusatzkosten das Profil aus den
  Steuerregeln des Shops (Abschnitt unten; ohne Regel das gemeinsame Profil der Artikel). Fehlt eines, bleibt der Beleg
  **immer Entwurf**, auch mit „gleich freigeben“ - die Steuer setzt ihr dann in Dolibarr. Der Pflichttext der
  Steuerregeln steht im öffentlichen Vermerk der Rechnung.
- **Geschäftspartner:** Mitglieder mit bestätigter Zuordnung bekommen ihren Geschäftspartner aus Dolibarr. Wer neu
  angelegt wird, heißt wie die an der Kasse bestätigte Rechnungsanschrift (Name oder Firma, Straße, PLZ, Ort) - nie wie
  der Anzeigename des Kontos. Bestehende Geschäftspartner ändert die Website nie. Gleiche E-Mail → „Zuordnung prüfen“.
- **Stand an der Bestellung:** Nummer und Zahlungsstand stehen an der Bestellung. Freigegeben → „wartet auf Zahlung“,
  in Dolibarr voll bezahlt (auch „bezahlt mit Abzug“) → „bezahlt“ – mit dem nächsten Lauf des Rechnungs-Jobs. Ein
  Entwurf ändert den Bestellstand nicht.
- **Storno:** Wird die Bestellung storniert oder läuft ab, bevor es einen Beleg gibt, schließt der Auftrag. Gibt es den
  Beleg schon, bleibt er - mit Prüffall „Storniert, Beleg existiert“ und, mit Schalter, Gutschrift-Entwurf.
- Ergeben die Zeilen nicht den Betrag der Bestellung (darf nicht vorkommen), entsteht kein Auftrag; der Grund steht an
  der Bestellung (`billing_error`), abgerechnet wird von Hand.

## Steuerliche Klärung des Shops (#1701)

Vor dem ersten öffentlichen Verkauf klärt der Vorstand mit der Vereinsbuchhaltung **schriftlich**, wie der Shop
steuerlich zu behandeln ist. Hier stehen nur die Fragen und danach die Regeln - keine Beträge, keine Namen, keine
Unterlagen. Die schriftliche Antwort selbst liegt beim Kassier, nicht im Repository.

**Stand:** offen - die Antwort der Buchhaltung steht noch aus. Bis dahin gilt: kein Satz wird angenommen, Shop-Belege
ohne Steuerprofil bleiben Entwurf, „Öffentlich“ ist gesperrt.

### Fragen an die Vereinsbuchhaltung

1. **Unternehmereigenschaft:** Wird der Verein durch den Verkauf von Merchandise umsatzsteuerlich Unternehmer? Was
   heißt das für die Gemeinnützigkeit (begünstigter Zweck, wirtschaftlicher Geschäftsbetrieb, Grenzen)?
2. **Rechnungshinweis:** Welcher Hinweis muss auf jeder Shop-Rechnung stehen (etwa zur Steuerbefreiung oder zum
   Steuersatz)?
3. **Mitglieder zum Selbstkostenpreis:** Wie sind Verkäufe an Mitglieder einzuordnen, die genau das zahlen, was der
   Verein an Printful zahlt (Ware, Versand, Steuer)?
4. **Vereinsaufschlag:** Wie ist der feste Aufschlag je Artikel bei Nicht-Mitgliedern zu behandeln - Teil des
   Warenpreises oder eigene Position?
5. **Versand und Zusatzkosten:** Welches Steuerprofil tragen Versand und Zusatzkosten von Printful auf der Rechnung?
6. **Sachpreise:** Wie werden Gewinne (Turniere, Gewinnspiele) und Tombola-Preise aus dem Shop behandelt?
7. **Vorsteuer:** Was gilt für die Umsatzsteuer, die Printful beim Einkauf verrechnet?
8. **Produktion im EU-Ausland:** Was folgt daraus, dass Printful in einem anderen EU-Land produziert und versendet?
9. **Rechnungsangaben:** Welche Pflichtangaben braucht die Rechnung, und reicht die Dolibarr-Rechnung dafür aus?
10. **Grenze:** Ab welchem Jahresumsatz des Shops muss der Verein reagieren (etwa Kleinunternehmergrenze, Grenze für
    den wirtschaftlichen Geschäftsbetrieb)?
11. **EU-Öffnung:** Was ändert sich, wenn der Shop später auch in andere EU-Länder liefert?

Zur Bestätigung schickt der Kassier je eine **Beispielrechnung** (Entwurf aus der Abnahme-Umgebung, mit erfundenen
Daten) für ein Mitglied und für ein Nicht-Mitglied mit. Erst wenn die Buchhaltung beide bestätigt hat, gilt die
Klärung als abgeschlossen.

### Aus der Antwort wird die Einstellung

Was die Buchhaltung entscheidet, trägt die Finanzen unter **Verwaltung → Finanzen → Shop → Einstellungen →
Steuerregeln** ein (jede Änderung mit Grund im Protokoll; jede Bestellung friert ihren Stand ein, eine Änderung gilt
nur für neue Bestellungen):

| Antwort zu Frage | Einstellung | Wirkung |
| --- | --- | --- |
| 1, 3, 4 | Steuerprofil je Produkt (Reiter Produkte, Schritt 1) | Profil der Artikelzeilen; der Aufschlag steckt in der Artikelzeile |
| 5 | Steuerprofil für Versand und Zusatzkosten | Profil der Zeilen „Versand“ und „Zusatzkosten Printful“ |
| 2, 9 | Pflichttext auf jeder Shop-Rechnung | steht im öffentlichen Vermerk der Rechnung |
| 10 | Umsatzgrenze im Jahr | Warnung auf der Shop-Seite ab 90 % und bei erreichter Grenze (Wiener Kalenderjahr ab dem Bestellen, auch unbezahlte und Bestellungen im Stand „Fehler“; ohne Storno, Ablauf, Retoure und Vereinsbestellungen) |
| alle | Rechnungsangaben → „Steuersätze geprüft“ | der Kassier bestätigt die Sätze je Profil (#322) |
| alle | „Steuer geklärt“ (nur Superadmin) | erst danach lässt sich „Öffentlich“ einschalten |

„Steuer geklärt“ lässt sich nur freigeben, wenn das Steuerprofil für Versand gesetzt und „Steuersätze geprüft“
bestätigt ist; solange die Freigabe gilt, lässt sich das Profil ändern, aber nicht leeren. Fragen 6, 7, 8 und 11
brauchen heute keine Einstellung: Gewinne und Vereinsbestellungen laufen ohne Shop-Rechnung, die Vorsteuer bucht der
Kassier in Dolibarr, und geliefert wird nur nach Österreich.

**Offen im Code:** Der Vereinsaufschlag steckt heute immer im Preis der Artikelzeile. Antwortet die Buchhaltung zu
Frage 4 „eigene Position“, braucht es dafür eine Änderung am Code; eine Einstellung gibt es dafür nicht.

### Entscheidung

Hier trägt der Vorstand nach der schriftlichen Antwort die **Regeln** ein (je Frage ein Satz, ohne Beträge und
Namen), mit Datum der Antwort und Datum der Bestätigung der Beispielrechnungen.

## Zahlungs-QR-Code bei Rechnungen (#1244)

**Offene Rechnungen lassen sich per Banking-App überweisen.** In Mein Bereich → Rechnungen & Unterlagen zeigt jede
eigene, offene Rechnung neben „Bezahlen“ die Angaben für eine Überweisung – Empfänger, IBAN, BIC, offener Betrag,
Rechnungsnummer als Verwendungszweck –, je Zeile mit **Kopieren**, und einen **Zahlungs-QR-Code** nach dem
europäischen Standard (EPC-QR, „GiroCode“). Den lesen die österreichischen Banking-Apps unter „Zahlen mit Code“; alles
ist dann ausgefüllt. Am Handy stehen zuerst die Kopier-Zeilen (am selben Gerät lässt sich der Code nicht scannen), der
Code klappt zum Scannen mit einem zweiten Gerät auf; ab Tablet steht er neben der Rechnung.

- **Einstellung:** Admin → Finanzübersicht → Rechnungsangaben → „Zahlungs-QR-Code bei Rechnungen“, gleich unter dem
  Bankkonto. Vorgabe **an**; der Schalter speichert sofort. Darunter steht, ob der Code gerade erscheint – mit
  Kontoinhaber, gekürzter IBAN und BIC – oder warum nicht.
- **Woher die Angaben kommen:** Kontoinhaber, IBAN und BIC liest die Website aus dem gewählten Bankkonto in Dolibarr
  (nur lesen, nie schreiben; Recht „Bankkonten einsehen“ im Modul Banken/Kassen). Offener Betrag und Rechnungsnummer
  kommen vom Beleg. Den Code baut der Browser; die Website speichert die Bankdaten nicht – sie liegen höchstens zehn
  Minuten im Speicher des Servers und stehen in keinem Log.
- **Wann es keinen Code gibt** (nur „Bezahlen“): Schalter aus, kein Bankkonto gewählt, Recht „Bankkonten einsehen“
  fehlt, beim Konto fehlt IBAN oder Kontoinhaber, die IBAN ist falsch, das Konto ist geschlossen oder führt nicht Euro,
  Dolibarr antwortet nicht (dann wartet die Liste höchstens fünf Sekunden und fragt eine Minute lang nicht neu). Dazu
  nur für offene Belege in Euro mit einem Rest ab 0,01 € – nie für Gutschriften oder bezahlte Belege. **Nennt ein Beleg
  in Dolibarr ein anderes Bankkonto** als das gewählte (ein früheres Konto, ein händisch angelegter Beleg), bekommt er
  keinen Code: Der Code soll nie ein anderes Konto zeigen als das PDF. Belege aus dem Vereinsmodul nennen kein eigenes
  Konto, für sie gilt das gewählte.
- **Was im Code steht:** Version 002, Zeichensatz UTF-8, SEPA-Überweisung (SCT), BIC, Empfänger (höchstens 70 Zeichen),
  IBAN, Betrag (`EUR36.00`) und die Rechnungsnummer als Verwendungszweck. Der Kassier erkennt die Zahlung in Dolibarr
  so an der Nummer.
- **Für die App:** Die Antwort von `GET /api/account/invoices` trägt je offenem Beleg `transfer` (`name`, `iban`, `bic`,
  `amount`, `currency`, `reference`) und oben `payment_qr` (an/aus). Die LionsAPP zeigt die Kopier-Zeilen in einem
  späteren Paket aus derselben Antwort.

| Stand bei „Zahlungs-QR-Code“ | Was tun |
| --- | --- |
| „Kein Bankkonto gewählt“ | Oben unter **Bankkonto** das Vereinskonto wählen und speichern. |
| „Recht „Bankkonten einsehen“ fehlt“ | Dolibarr → Benutzer & Gruppen → Website-Benutzer → Rechte → Banken/Kassen → „Bankkonten einsehen“ anhaken, Seite neu laden. |
| „keine IBAN“ / „Kontoinhaber fehlt“ / „IBAN falsch“ | In Dolibarr unter Bank/Kasse → Konto → Ändern eintragen bzw. korrigieren, Seite neu laden. |
| „Konto geschlossen“ / „nicht Euro“ | Oben ein offenes Euro-Konto wählen. |

## Das PDF zum Beleg (#840)

**Jeder freigegebene Beleg hat sofort sein PDF.** Dolibarrs Oberfläche erzeugt das PDF beim
Freigeben selbst – die Schnittstelle, über die die Website arbeitet, tut das nicht. Deshalb lässt
die Website das PDF gleich nach dem Freigeben erzeugen (`PUT /documents/builddoc`, mit der
Vorlage des Belegs). Damit liegt es in Dolibarr am Beleg (mailen aus Dolibarr geht sofort), und
Mitglieder wie Gäste laden es auf der Website unter „Meine Rechnungen“.

- **Sprache:** Admin → Finanzübersicht → Rechnungsangaben → „Sprache der Rechnungs-PDFs“, Vorgabe
  Deutsch (Österreich). Ohne Angabe nähme Dolibarr die Sprache des Website-Benutzers – steht die
  auf „automatisch“, käme ein englisches PDF heraus.
- **Entwürfe** bekommen kein PDF; erst der freigegebene Beleg.
- **Scheitert das Erzeugen** (Recht fehlt, PDF-Vorlage kaputt, Dolibarr kurz weg), bleibt der
  Beleg gültig und die Anmeldung auch. Der Grund steht am Auftrag (Finanzen → Auftrag öffnen);
  der Abgleich versucht es stündlich wieder.
- **Von Hand freigegeben:** Gebt ihr einen Entwurf in Dolibarr frei, übernimmt der Abgleich das
  PDF aus Dolibarr; entstand dort keins (z. B. mit `MAIN_DISABLE_PDF_AUTOUPDATE`), baut er es.
- **Belege von vor dem Update:** Finanzen zeigt „N freigegebene Belege ohne bestätigtes PDF“ mit
  dem Knopf **Fehlende PDFs nachziehen** – einmal drücken, das Ergebnis steht in Worten da
  („3 PDFs erzeugt, 5 hatten schon eins“). Danach erledigt das der Abgleich.
- **Gäste:** Fehlt die Datei beim Herunterladen noch, erzeugt die Website sie in diesem Moment
  einmal – niemand muss auf den Abgleich warten.

## „Deine Rechnung ist da“ (#841)

**Wer sich anmeldet, erfährt, sobald die Rechnung freigegeben ist.** Die Meldung nennt den
Vorgang, den Betrag und das Zahlungsziel („Weihnachtsfeier: 40,00 €, zahlbar bis 17.10.2026.“) und
führt direkt zum Beleg im Konto – im Web öffnet sich das PDF, in der App der Beleg.

- **Wege:** Postfach in Web und App, Push und Mail. Die Mail hat einen **Link, keinen Anhang** –
  das PDF bleibt hinter der Anmeldung. **Discord ist kein Weg** dafür: Beträge gehören nicht in
  einen fremden Dienst, auch nicht als Direktnachricht.
- **Einstellungen:** Profil → Benachrichtigungen → „Rechnungen“ (Postfach, Push, E-Mail).
- **Einmal je Beleg**, ausgelöst von der Freigabe: gleich beim Anlegen („gleich freigeben“) oder,
  wenn ihr den Entwurf in Dolibarr von Hand freigebt, beim nächsten Abgleich.
- **Wartet auf das PDF** – höchstens zwei Stunden; danach kommt sie trotzdem, der Download im
  Konto baut ein fehlendes PDF selbst.
- **Nie** für Entwürfe, nie nach einer Abmeldung, nie für Gutschriften – und Belege, die schon vor
  dem Update freigegeben waren, bleiben still (kein Schwall alter Rechnungen).

## Nach dem Beleg: Zahlungsstand, Prüffälle, Erstattungen (#321)

**Dolibarr ist führend für den Beleg und das Geld, die Website für die Buchung.** Die Website
schreibt nach dem Anlegen nie mehr an einem Beleg – sie liest. Offene Belege alle zehn Minuten,
bezahlte, gutgeschriebene und aufgegebene einmal am Tag (damit eine späte Gutschrift oder eine
Löschung nicht unbemerkt bleibt); „Alles abgleichen“ in der Finanzübersicht liest sofort alles.

**Zahlungsstand** je Beleg, aus Summe, Rest, Zahlungsziel und Gutschriften in Dolibarr:

| Stand | Bedeutung |
| --- | --- |
| Entwurf | noch nicht freigegeben – in Dolibarr prüfen und freigeben |
| offen | freigegeben, nichts bezahlt, Zahlungsziel nicht erreicht |
| teilweise bezahlt | eine Zahlung ist da, ein Rest offen (steht dabei) |
| überfällig | Zahlungsziel vorbei, Rest offen |
| bezahlt | Rest null |
| bezahlt mit Abzug | in Dolibarr als „Bezahlt (mit Abzug)“ abgeschlossen: nichts mehr offen, der Rest steht als „erlassen“ dabei |
| Überzahlung | mehr Geld als der Beleg verlangt → Prüffall |
| gutgeschrieben | eine Gutschrift in Dolibarr deckt den Beleg |
| aufgegeben | in Dolibarr als uneinbringlich/aufgegeben markiert |

Bei jedem Beleg steht, wie frisch der Stand ist („Stand 23.09., 11:40“). Konnte Dolibarr nicht
lesen, steht der Grund dort – nichts wird still alt.

**Bezahlt mit Abzug (#2226).** Dolibarr rechnet den Rest als Summe minus Zahlungen und Gutschriften, bei einem Abschluss mit
Abzug bleibt er dort also stehen. Die Website zeigt ihn nicht als offen, sondern als „20,00 € erlassen“. Erlassen ist kein Geld:
Es zählt weder als bezahlt noch zur Erstattungsgrenze und steht in den Summen und im CSV für sich. Die Person sieht schlicht
„bezahlt“.

**Grund und Anmerkung**, die ihr beim Abschluss in Dolibarr eintragt, stehen in Liste und Detail, Änderungen im Verlauf; das gilt
auch für aufgegebene Belege. Die Anmerkung ist freier Text und bleibt in der Verwaltung: nicht in „Meine Rechnungen“, nicht in der
App, nicht in Mails, nicht im CSV (dort steht nur der Grund). In der Auskunft an die Person steht sie, bei einer Kontolöschung fällt
sie auf der Website weg. Liefert Dolibarr die beiden Felder nicht, steht „bezahlt mit Abzug“ ohne Grund da. Ältere Belege bekommen
den Stand beim nächsten Nachlesen, ohne dass ihr etwas tun müsst.

**Welcher Weg in der Kassa?** Ein Hinweis aus der Praxis, keine Steuerberatung. Im Zweifel Kassier, Rechnungsprüfung oder
Steuerberatung fragen.

| Was passiert ist | Weg in Dolibarr | Auf der Website |
| --- | --- | --- |
| Leistung fiel weg oder die Rechnung war zu hoch (Begleitperson kam nicht) | Teil-Gutschrift über den Betrag, auf die Rechnung anwenden | bezahlt, sobald der Rest gezahlt ist; die Gutschrift steht dabei |
| Verein übernimmt das Essen wegen eines Gewinns | Teil-Gutschrift mit dem Grund im Text, auf die Rechnung anwenden | wie oben |
| Festes Preisgeld wird verrechnet | Zahlung als Verrechnung, das Preisgeld als Ausgabe buchen | bezahlt; die Verrechnung zählt wie jede gebuchte Zahlung, auch für die Erstattungsgrenze |
| Echter Nachlass, Kleinbetrag bewusst erlassen | „Bezahlt (mit Abzug)“ mit Grund und Anmerkung | bezahlt mit Abzug, Betrag als erlassen |

Eine Gutschrift, die nicht auf die Rechnung angewendet ist, lässt den Rest offen. Freigegebene Rechnungen nicht löschen, nur
Entwürfe dürfen weg.

**Entwurf in Dolibarr gelöscht (#2226).** Antwortet Dolibarr bei einem Entwurf mit „nicht gefunden“ und findet ihn auch über die
Auftragskennung nicht, gilt der Beleg als entfernt: Er verschwindet aus „Angelegte Rechnungen“ und den Summen, ein Prüffall dazu
ist erledigt, das steht im Protokoll und im Verlauf. Die Anmeldung bleibt, nur ohne Beleg. Neu angelegt wird nichts von selbst:
Der Auftrag steht bei den offenen mit **Freigeben** (legt einen neuen Beleg an) und **Keine neue Rechnung** (beendet den Auftrag,
die Person sieht den Betrag als storniert). Bis dahin ändert die Begleitpersonen nur die Turnierleitung. War die Buchung schon storniert, ist er ohne weiteres Zutun zu Ende. Wurde die Buchung
nach dem Beleg geändert, bleibt dieser Prüffall offen: Vor dem Freigeben den Preis prüfen. Ein Verbindungsfehler oder die
Fehlerseite eines Webservers davor beweisen nichts, dann bleibt alles, wie es ist. Bei einem **freigegebenen** Beleg bleibt es beim
Prüffall unten.

**Prüffälle.** Wenn Buchung und Beleg auseinanderlaufen, ändert die Website nichts – weder in
Dolibarr noch am eingefrorenen Preis. Sie legt einen Prüffall an und sagt, was zu tun ist:

| Prüffall | Wann | Was ihr tut |
| --- | --- | --- |
| Storniert, Beleg existiert | jemand sagt ab, die Rechnung ist schon da | Entwurf in Dolibarr löschen oder Gutschrift mit Bezug anlegen; bezahltes Geld erstatten |
| Buchung nach dem Beleg geändert | Begleitpersonen ändern sich nach der Rechnung | in Dolibarr korrigieren (Gutschrift + neuer Beleg oder Nachberechnung) oder den Beleg stehen lassen; der Fall nennt alt und neu |
| Wieder angemeldet, Beleg gilt weiter | eine stornierte Anmeldung kommt zurück, die Rechnung gibt es schon („Anmeldung wieder aktiviert“ durch die Leitung, „Nach Storno selbst neu angemeldet“, beim Turnier auch „Nach Storno von der Warteliste nachgerückt“ und nach einer weggenommenen Ablehnung, #2184, #2368, #2250) | in Dolibarr **nichts gutschreiben und nichts erstatten**, einen Gutschrift-Entwurf zur Abmeldung löschen statt freigeben. Nennt der Fall einen anderen aktuellen Preis, entscheidet ihr (Beleg stehen lassen oder korrigieren) und erledigt mit Grund. Ein zweiter Auftrag entsteht nicht. Liest der Abgleich den Beleg unverändert (keine Gutschrift, kein Entwurf dazu, Betrag stimmt), erledigt er „Storniert, Beleg existiert“ und „Zahlung auf stornierte Buchung“ von selbst – auch bei anderem Preis, denn gutgeschrieben und erstattet wird nichts; Geld, das während des Stornos kam, gehört zum Beleg. Beim selben Preis erledigt er auch diesen Fall. Wird der Entwurf nach der Rückkehr in Dolibarr gelöscht, ist der Fall beim selben Preis mit erledigt; bei anderem Preis bleibt er offen, der Auftrag sagt „Preis prüfen“. Wird nach der Rückkehr gutgeschrieben (laut Datum der Gutschrift in Dolibarr), öffnet sich der Fall wieder, die Finanzübersicht nennt den gutgeschriebenen Betrag; erledigt kommt er für dieselbe Gutschrift nicht wieder, erst eine weitere öffnet einen neuen. Eine Gutschrift ohne Datum zählt nur, wenn es den Fall zur Rückkehr schon gibt – Rückkehren aus der Zeit vor #2250 bekommen so keinen neuen Fall für eine ältere Gutschrift. Wird die Person wieder storniert, erledigt er sich, es gilt der Storno-Fall. Ist der Beleg schon voll gutgeschrieben oder aufgegeben, gilt er nicht mehr: kein Prüffall, die Rückkehr bekommt einen neuen Auftrag zum aktuellen Preis |
| Gutschrift-Entwurf trotz Rückkehr | die Person meldet sich wieder an, während oder nachdem die Website den vorgemerkten Gutschrift-Entwurf angelegt hat | der Beleg gilt weiter: den Gutschrift-Entwurf in Dolibarr löschen – der Abgleich erledigt den Fall dann von selbst (#2250). Ein offener Fall „Storniert, Beleg existiert“ zum selben Auftrag erledigt sich dabei von selbst |
| Überzahlung | mehr bezahlt als verlangt | Differenz erstatten oder als Spende vereinbaren |
| Zahlung auf stornierte Buchung | Geld kommt für eine abgesagte Anmeldung | nicht reaktivieren – in Dolibarr erstatten oder eine Gutschrift mit Bezug anlegen und in ein Guthaben umwandeln; der Fall schließt sich dann von selbst (#2664). Sonst mit Grund erledigen |
| Betrag weicht ab | der Beleg in Dolibarr lautet auf einen anderen Betrag als der eingefrorene Preis | Beleg prüfen; wenn richtig, Fall mit Grund erledigen |
| Empfänger weicht ab | der Beleg hängt an einem anderen Geschäftspartner | Zuordnung prüfen |
| Beleg nicht mehr in Dolibarr | Dolibarr kennt die Nummer eines freigegebenen Belegs nicht mehr | nachsehen; die Website legt keinen zweiten an |

Ein Fall wird **mit Grund** erledigt („Gutschrift GA2026-0003 angelegt, 20 € am 24.09.
überwiesen“). Sieht der Abgleich, dass Dolibarr den Fall aufgelöst hat (Gutschrift über den
ganzen Betrag, Beleg aufgegeben, Betrag stimmt wieder), erledigt er ihn selbst und schreibt das
dazu. **Zahlung auf stornierte Buchung (#2664)** schließt sich, sobald Gutschriften zum Beleg im Status **bezahlt** – in ein
Guthaben umgewandelt oder erstattet – das Geld nach dem Storno decken („In Dolibarr ausgeglichen (Gutschrift …)“). Ein Entwurf
oder eine nur freigegebene Gutschrift reicht nicht. Ein erledigter Fall (von selbst oder von Hand) kommt beim nächsten Abgleich
nicht wieder; erst weiteres Geld öffnet einen neuen. Die Rechnung, die mit dem Guthaben bezahlt wird, steht als „bezahlt“ da,
oder als „bezahlt mit Abzug“, wenn Dolibarr einen Rest stehen lässt und ihr sie so schließt. Offene Prüffälle stehen als Aufgabe auf der Admin-Startseite (nur für Finanzen). Der Umschalter
**Offen/Erledigt** in Finanzen zeigt die erledigten als Nachweis: wer, wann, mit welchem Grund. Zähler und
Liste folgen derselben Auswahl (Art, Veranstaltung, Person).

**Gutschrift-Entwurf bei Abmeldung (#843, Schalter in Finanzen, Vorgabe aus).** Mit dem Haken
„Gutschrift-Entwurf bei Abmeldung anlegen“ legt die Website nach einer Abmeldung mit freigegebenem
Beleg in Dolibarr **einen Entwurf** über den ganzen Betrag an – mit Bezug auf den Beleg und denselben
Zeilen. Der Prüffall nennt den Entwurf; ihr prüft (Teilbetrag?) und gebt ihn frei, danach erledigt
der Abgleich den Fall von selbst. Die Website gibt **nie** eine Gutschrift frei.

- Die Abmeldung merkt den Entwurf nur vor; angelegt wird er beim nächsten Abgleich.
- Ist der Beleg noch Entwurf, gibt es keine Gutschrift – der Fall sagt „in Dolibarr löschen“.
- Gibt es in Dolibarr schon eine Gutschrift zum Beleg, wird sie übernommen, keine zweite angelegt.
- Scheitert das Anlegen, steht der Grund am Fall; nach drei Versuchen legt ihr ihn von Hand an.
- Haken aus: wie bisher, vorgemerkte und noch nicht angelegte Entwürfe fallen weg.
- Kommt die Person zurück, bevor der Entwurf angelegt ist (#2184: selbst neu angemeldet oder von der Leitung wieder aktiviert),
  fällt die Vormerkung weg: Die Buchung gilt am Auftrag wieder als gebucht, eine Zahlung ist dann keine „Zahlung auf stornierte
  Buchung“, und die Summen zählen sie wieder. Wird der Beleg (noch Entwurf) danach in Dolibarr gelöscht, wartet der Auftrag auf
  **Freigeben** oder **Keine neue Rechnung**, statt mit dem Storno zu enden. Der Verlauf des Auftrags zeigt jeden Storno und jede
  Rückkehr („Buchung wieder aufgenommen“) mit Grund.
- Liegt der Gutschrift-Entwurf der Website schon in Dolibarr (oder entsteht er gerade, während die Person zurückkommt), bleibt er
  am Auftrag vermerkt, und es öffnet sich der Prüffall **Gutschrift-Entwurf trotz Rückkehr**: Der Beleg gilt weiter, löscht den
  Entwurf in Dolibarr.
- Weil der Auftrag diesen Entwurf weiter vermerkt, merkt die Website bei einem **erneuten Storno** keine neue Gutschrift vor. Habt
  ihr den Entwurf gelöscht, legt bei einem erneuten Storno die Gutschrift von Hand an (der Fall „Storniert, Beleg existiert“ sagt es).
- Ein Auftrag schreibt seinen Beleg nur an die Anmeldung, solange sie seinen eingefrorenen Preis trägt; nach einer Rückkehr mit neuem
  Auftrag bleibt ein alter, gutgeschriebener Beleg so beim alten Auftrag. Altaufträge ohne Preis-Kennung (von vor #1184) gleicht der
  Abgleich weiter nur über die Anmeldung ab.

**Gutschrift ≠ Erstattung.** Die Gutschrift gleicht den Beleg in Dolibarr aus. Erstattet ist erst,
was tatsächlich zurücküberwiesen (oder bar zurückgegeben) wurde – das haltet ihr im Detail des
Auftrags fest: Betrag, Tag, Referenz, Grund. Nie mehr als bezahlt abzüglich schon erstattet – das
gilt auch, wenn zwei Leute im selben Moment eintragen: zusammen kommen sie nie über den bezahlten
Betrag (#1034). Wird dieselbe Eingabe nochmals abgeschickt (Antwort ging verloren, erneut
geklickt), bleibt es bei einem Eintrag; jede geänderte Eingabe ist eine neue Erstattung. Die
Website löst keine Überweisung aus. Der Verlauf je Auftrag zeigt beides getrennt: Zahlungen,
Gutschriften, Erstattungen, Storno, Prüffälle, Freigaben.

**Summen je Veranstaltung** (Filter „Veranstaltung“ in der Finanzübersicht): gebucht, fakturiert,
bezahlt, offen, gutgeschrieben, erlassen (sobald es etwas gibt), erstattet – jede Belegrevision zählt einmal, stornierte
Aufträge ohne Beleg zählen nicht mit. **CSV** exportiert die angelegten Belege für den Kassier – nur
Nummer, Tag des Anlegens, Angebot, Person, Beträge, Grund des Abschlusses, Stand; keine Adressen, Bankdaten, Anmerkungen oder Dolibarr-Nummern.
Die Datei kommt vom Server (#2131) und ist **vollständig**: Die Liste auf der Seite zeigt höchstens 250
Rechnungen und 200 offene Aufträge und sagt „N von M“; der Export hat keine Grenze. **Export von/bis**
wählt einen Zeitraum nach dem Tag, an dem die Website den Beleg angelegt hat (Wiener Uhr). Das Rechnungsdatum in
Dolibarr kann davon abweichen, etwa bei einem Beleg zum Jahreswechsel: Maßgeblich für die Buchhaltung bleibt Dolibarr. Die
Beträge stehen wie auf der Seite; jeder Export steht mit Auswahl und Zeilenzahl im Protokoll.

**Steuersätze bestätigt.** Was je Steuerprofil auf den Beleg käme (ohne Umsatzsteuer 0 %,
Normalsatz 20 %, ermäßigt 10 %), steht unter Admin → Finanzübersicht → Rechnungsangaben. Der Haken
„Steuersätze geprüft“ (Kassier oder Steuerberatung, mit Name und Tag) ist – neben den
Konditionen – Voraussetzung für „Rechnungen gleich freigeben“. Ohne ihn bleibt jeder Beleg
Entwurf; wird er zurückgenommen, geht das automatische Freigeben mit aus.

## Was hängt: drei Blicke für den Kassier (#842)

In **Finanzen** stehen über den angelegten Rechnungen drei Knöpfe mit Zahl. Ein Klick zeigt nur
diese Belege, der **CSV-Export** folgt der Auswahl (Dateiname mit dem Blick), und jeder Beleg hat den
Link **„In Dolibarr“** zur Rechnungskarte. Ohne Treffer steht dort „Alles in Ordnung“.

- **PDF fehlt:** freigegeben, aber kein bestätigtes PDF (siehe oben, „Fehlende PDFs nachziehen“).
- **Entwurf seit mehr als 7 Tagen:** angelegt, aber noch nicht freigegeben.
- **Überfällig:** Zahlungsziel vor heute (Wiener Tag), Rest offen – auch teilweise bezahlte. Gerechnet
  wird mit dem Datum, nicht erst nach dem nächsten Abgleich. Bezahlt, bezahlt mit Abzug, gutgeschrieben
  oder aufgegeben ist nie überfällig.
- **Tageszentrale:** „Belege prüfen – 3 überfällig · 1 ohne PDF“ führt direkt zum dringendsten
  Blick. Die Zahlen bekommt nur, wer den Bereich Finanzen hat.

## Wenn etwas schiefgeht

- **Dolibarr antwortet nicht** (Ausfall, Netz): Aufträge bleiben „neu“ und werden weiter versucht,
  nach fünf Fehlversuchen „gescheitert“ – Text lesen, Ursache beheben, „Erneut versuchen“. Der
  Abgleich der Belege meldet den Fehler am Beleg und versucht es beim nächsten Lauf wieder.
- **Recht fehlt** (403): Text nennt das Recht; beim Website-Benutzer in Dolibarr setzen.
- **PDF fehlt** am Beleg: Grund am Auftrag lesen (meist das Recht „Rechnungen
  erstellen/bearbeiten“ oder die PDF-Vorlage für Rechnungen in Dolibarr), beheben, dann
  „Fehlende PDFs nachziehen“ – oder auf den Abgleich warten.
- **Antwort verloren** (Beleg angelegt, Website hat es nicht mehr gespeichert): Der nächste Lauf
  findet den Beleg über die Auftragskennung (`ref_ext`) wieder – es entsteht nie ein zweiter.
- **Falsche Zuordnung**: In Dolibarr richtigstellen; der Abgleich meldet „Empfänger weicht ab“,
  bis der Beleg am erwarteten Geschäftspartner hängt oder ihr den Fall mit Grund erledigt.
- **Notschalter**: Haken „Schreibzugriff einschalten“ (Admin → Dolibarr) aus → die Website legt
  nichts mehr an, liest aber weiter; nichts geht verloren, Aufträge warten. Modus „Vorschau“
  stoppt auch das Lesen der Belege.
- **Nach Restore oder Replay**: Vor dem Wiedereinschalten „Alles abgleichen“ laufen lassen –
  vorhandene Belege werden über die Auftragskennung erkannt, es entstehen keine Doppelbelege.

## Aufbewahrung und Kontolöschung

Belege und Zahlungen leben in Dolibarr (dort gilt die Aufbewahrung der BAO, sieben Jahre). Die
Website hält je Auftrag nur Betrag, Positionen, Belegnummer, Zahlungsstand, Grund und Anmerkung des
Abschlusses und Zeitpunkte. Löscht jemand sein Konto, bleibt der Auftrag mit Betrag, Belegnummer und Grund
(Nachweis gegenüber Dolibarr), verliert aber Name, E-Mail und die Anmerkung; die Zuordnung Konto ↔ Geschäftspartner fällt weg. Der Verlauf
enthält keine Bankdaten – sie stehen nie auf der Website.

## Was noch nicht geht

- **Mahnwesen-Stand aus Dolibarr** (Mahnstufe, Gebühren) auf der Website – wartet auf die API des
  Moduls dolibarr-mahnwesen; bis dahin: in Dolibarr nachsehen.
- **Einzelrechnungen je Spieler** bei Team-Startgeldern; Preisgelder (#323).
- **Online-Zahlung** (Zahlungsanbieter) – bewusst nicht; Überweisung mit Zahlungsziel.

## Was ihr in Dolibarr einrichtet

Entscheidung des Betreibers (22.09.): **ein** Website-Benutzer in Dolibarr macht alles – lesen
und schreiben. Der Haken „Schreibzugriff einschalten“ ist die Sicherung.

1. Beim Website-Benutzer (kein Administrator) diese Rechte setzen:
   - Geschäftspartner: einsehen, erstellen/bearbeiten, „Zugriff auf alle Geschäftspartner und
     deren Objekte erweitern“ – sonst darf er für niemanden eine Rechnung anlegen.
   - Rechnungen: einsehen, erstellen/bearbeiten – das braucht Dolibarr auch, um das PDF zu
     erzeugen. **Nicht:** Zahlungen erstellen, löschen.
   - Produkte und Leistungen: einsehen; **für den Shop-Abgleich (#3035) zusätzlich erstellen/ändern** (nie löschen) – die Website
     legt je veröffentlichtem Shop-Produkt `SHOP-<KURZNAME>` an, hält Bezeichnung, Preis, Steuersatz und „verkaufbar“ aktuell und
     deaktiviert archivierte (alle 10 Minuten, nur mit dem Schalter „Rechnungen schreiben“). Einmal am Tag liest sie jedes Produkt
     zurück: In Dolibarr von Hand geänderte Werte (auch die Referenz) setzt sie wieder auf die des Shops, ein gelöschtes Produkt
     legt sie neu an. Der Shop führt – Änderungen in Dolibarr fließen nicht in die Website zurück, Bezeichnung und Preis also
     immer im Shop pflegen. Die Referenz bleibt, auch wenn der Kurzname im Shop wechselt; eine Referenz, die schon ein anderes
     Shop-Produkt hält, wird nie übernommen. Fehler stehen im Admin-Protokoll (einmal je Fehlerart). Steht dort
     `ref_conflict` (zwei sehr lange Kurznamen ergeben gekürzt dieselbe Referenz), den Kurznamen des betroffenen, noch nicht
     verknüpften Produkts im Shop so ändern, dass er sich in den ersten 35 Zeichen unterscheidet – der nächste Lauf legt es an. Fremde Referenzen (`MB-…`, `SPO-…`,
     `GET-…`) bleiben unberührt. Mitglieder: einsehen. Bank: einsehen (für die Kontenliste
     bei den Rechnungskonditionen – sonst Nummer eintippen).
   - Vereine (Österreich): die vier Rechte des Moduls, darunter „Mitglieder und Geschäftspartner
     verknüpfen und abgleichen“.
2. Admin → Dolibarr → Funktionen: Schalter **Rechnungen schreiben** an (nur System).
   Der Modus muss auf „Live“ stehen. Ohne Schalter schreibt die Website nichts.
3. Der Kassier trägt unter **Admin → Finanzübersicht → Rechnungsangaben** (#1358) ein:
   Zahlungsziel 30 Tage, Zahlungsart Banküberweisung, Bankkonto Girokonto („Vorschlag
   übernehmen“, Konto prüfen), die Sprache der PDFs und den Haken „Steuersätze geprüft“. Dafür
   reicht der Bereich Finanzen; Adresse, Schlüssel und Modus sieht er nicht. Fehlt die
   Kontenliste, dem Website-Benutzer das Recht „Bank: einsehen“ geben oder die Nummer eintippen.
4. Haken **Rechnungen gleich freigeben** (ebenfalls unter Rechnungsangaben) erst setzen, wenn ein
   paar Entwürfe in Dolibarr geprüft sind und die Zeilen stimmen (Steuer, Leistung, Text). Er
   geht erst mit vollständigen Angaben und geprüften Steuersätzen.
5. Steuer: Das Steuerprofil je Position („ohne Umsatzsteuer“, „Normalsatz“, „ermäßigt“) ist ein
   Buchhaltungsentscheid. Für einen gemeinnützigen Verein ohne Umsatzsteuerpflicht bleibt es bei
   „ohne Umsatzsteuer“ – im Zweifel den Steuerberater fragen. Mit Steuer rechnet die Website den
   Nettopreis aus dem Bruttobetrag; Dolibarr rundet selbst – deshalb erst Entwürfe prüfen.
6. Optional bleibt ein eigener Schlüssel eines zweiten Benutzers möglich (Admin → Dolibarr →
   „Optional: eigener Schlüssel“).

## Wer darf was

- **Finanzen** (Bereich): Kosten an Events und Startgelder an Turnieren pflegen,
  Finanzübersicht sehen, Aufträge freigeben, Prüffälle erledigen, Erstattungen festhalten,
  Belege nachlesen und exportieren. Club-Admin und Superadmin haben ihn; anderen gibt ihn der
  Superadmin unter Admin → Alle Benutzer als Freigabe. Wie jeder Adminbereich verlangt er
  Zwei-Faktor; jede dieser Aktionen steht mit Person und Grund im Audit-Log.
- **Steuersätze bestätigen** und die Dolibarr-Anbindung selbst (Adresse, Schlüssel, Schreibzugriff)
  gehören zum Bereich **System** – Finanzen sieht die Anbindung, ändert sie nicht.
- **Turnierleitung** bearbeitet Events und Turniere weiterhin – ohne den Bereich Finanzen sieht
  sie die Abschnitte „Kosten und Abrechnung“ und „Startgeld“ nicht, und der Server lehnt
  Änderungen daran ab.
- Die Teilnehmerliste zeigt keine Beträge; der eigene Preis steht nur bei der eigenen Anmeldung.
