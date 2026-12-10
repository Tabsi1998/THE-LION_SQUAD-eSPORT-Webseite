"""Rechtstexte des Vereinsshops (#1702) - **Entwurf**.

Die Agenten schreiben den Entwurf, der Verein lässt ihn vor dem ersten Verkauf rechtlich prüfen (Entscheidung Obmann).
Solange ``DRAFT`` gilt, trägt jede Seite den Hinweis „Entwurf“. Die Shop-Bedingungen stehen nur in der Vorschau im
Admin (``GET /api/admin/shop/legal``); öffentlich verlinkt werden sie erst mit den Shop-Seiten und dem Checkout
(#1712, #1714). **Ausnahme:** Ab der Shop-Stufe „Vereinsmitglieder“ zeigt die öffentliche Datenschutzerklärung den
Abschnitt ``privacy_section`` - als Entwurf, solange ``DRAFT`` gilt. Bis zur Rechtsprüfung darum die Stufe nicht über
„Nur Admins (Test)“ stellen. Offene Punkte für die Prüfung stehen in ``docs/SHOP.md`` (Abschnitt „Rechtstexte“).

Aufbau wie ``services/site_texts``: Abschnitte aus Blöcken, die Website rendert sie mit derselben Rechtsseite. Die
Anker (``ANCHORS``) sind die Sprungziele, auf die der Checkout verlinkt - etwa der Widerruf bei personalisierter Ware.

Keine personenbezogenen Beispiele: Die Texte nennen nur den Verein (aus den öffentlichen Vereinsdaten) und Printful.
"""
from __future__ import annotations

from services.club_name import CLUB_NAME
from services.legal_blocks import address_lines, info, link, lst, mail, p, section, site

DRAFT = True
# Fassung der Texte. Der Checkout (#1714) speichert sie mit der Bestätigung, damit klar ist, welcher Text galt.
VERSION = "entwurf-2026-12-08"
PAGE = "shop"
TITLE = "Shop-Bedingungen"

# Sprungziele für Links aus Checkout und Bestellbestätigung (#1714): /shop/bedingungen#<anker>.
ANCHORS = {
    "terms": "agb",
    "payment": "zahlung",
    "shipping": "versand",
    "withdrawal": "widerruf",
    "warranty": "gewaehrleistung",
    "privacy": "datenschutz-shop",
}

PAYMENT_DAYS = 14                 # Zahlungsziel (Entscheidung Obmann 07.12.2026)
REMINDER_DAYS = (10, 17)          # Erinnerungen nach Rechnungsdatum
PRINT_FILE_RETENTION_DAYS = 90    # Druckdateien mit Name nach Abschluss der Bestellung (#1731)

DRAFT_NOTICE = ("**Entwurf - noch nicht gültig.** Diese Bedingungen sind ein Entwurf und werden vor dem ersten Verkauf "
                "rechtlich geprüft. Stellen in eckigen Klammern sind noch offen.")


def _club(legal: dict) -> str:
    return legal.get("legal_name") or legal.get("club_name") or CLUB_NAME


def _contact(legal: dict) -> str:
    email = legal.get("contact_email")
    return mail(email) if email else link("das Kontaktformular", "/contact")


def seller_section(legal: dict) -> dict | None:
    return section("verkaeufer", "Verkäufer", info([
        ("Verkäufer", _club(legal)),
        ("Adresse", address_lines(legal)),
        ("ZVR-Zahl", legal.get("zvr_number")),
        ("Website", site(legal.get("domain"))),
        ("Kontakt", _contact(legal)),
    ]))


def terms_section(legal: dict) -> dict | None:
    club = _club(legal)
    return section(ANCHORS["terms"], "Allgemeine Geschäftsbedingungen",
                   p(f"Diese Bedingungen gelten für alle Bestellungen im Vereinsshop von {club} (im Folgenden „wir“). "
                     "Sie richten sich an Verbraucherinnen und Verbraucher; zwingende Rechte nach dem Konsumentenschutzgesetz, "
                     "dem Fern- und Auswärtsgeschäfte-Gesetz und dem Verbrauchergewährleistungsgesetz bleiben unberührt."),
                   p("**Wer bestellen kann:** Je nach Freigabe des Shops Vereinsmitglieder oder alle mit einem Konto auf dieser "
                     "Website. Geliefert wird nur nach Österreich."),
                   p("**Vertragsschluss:** Die Darstellung der Artikel ist kein bindendes Angebot. Mit „Zahlungspflichtig bestellen“ "
                     "gibst du ein verbindliches Angebot ab. Der Vertrag kommt zustande, sobald wir die Bestellung per E-Mail "
                     "bestätigen und die Rechnung schicken. Lehnen wir eine Bestellung ab (etwa weil ein Artikel nicht mehr "
                     "lieferbar ist), sagen wir dir das umgehend; eine schon bezahlte Summe zahlen wir zurück."),
                   p("**Personalisierte Artikel:** Bei Artikeln mit Gamertag oder Vereinsnummer wird genau der Text gedruckt, "
                     "den du bei der Bestellung angibst bzw. bestätigst. Prüfe ihn vor dem Absenden. Inhalte, die Rechte Dritter "
                     "verletzen, beleidigend oder rechtswidrig sind, drucken wir nicht; die Bestellung wird dann storniert."),
                   p("**Preise:** Alle Preise sind Endpreise in Euro. Versandkosten und der Gesamtbetrag stehen vor dem Absenden "
                     "der Bestellung. [offen: Hinweis zur Umsatzsteuer - hängt von der steuerlichen Einordnung des Shops ab.]"),
                   p("**Haftung:** Wir haften nach den gesetzlichen Bestimmungen. Für leichte Fahrlässigkeit haften wir nicht; "
                     "das gilt nicht für Personenschäden und nicht, soweit das Gesetz eine Beschränkung verbietet."),
                   p("**Recht und Gerichtsstand:** Es gilt österreichisches Recht unter Ausschluss des UN-Kaufrechts. Zwingende "
                     "Verbraucherschutzbestimmungen des Staates, in dem du deinen gewöhnlichen Aufenthalt hast, bleiben "
                     "unberührt. [offen: Hinweis auf eine Schlichtungsstelle, etwa die Internet Ombudsstelle.]"))


def payment_section(legal: dict) -> dict | None:
    first, second = REMINDER_DAYS
    return section(ANCHORS["payment"], "Zahlung",
                   p("**Überweisung vorab:** Bezahlt wird per Banküberweisung auf das Vereinskonto. Kontodaten und "
                     "Verwendungszweck stehen auf der Rechnung, die du nach der Bestellung per E-Mail bekommst."),
                   p(f"**Zahlungsziel:** {PAYMENT_DAYS} Tage ab dem Rechnungsdatum. Gedruckt und versendet wird erst, wenn "
                     "der Betrag vollständig auf dem Vereinskonto eingegangen ist."),
                   p(f"**Erinnerung:** Ist der Betrag nach {first} Tagen nicht eingegangen, erinnern wir dich per E-Mail, "
                     f"nach {second} Tagen ein zweites Mal. Mahngebühren verrechnen wir nicht. Bleibt die Zahlung aus, können "
                     "wir die Bestellung stornieren; das entscheidet der Verein im Einzelfall, nicht automatisch."),
                   p("**Andere Zahlungsarten** (Karte, Nachnahme, Bar) gibt es nicht. Der Verein bittet nie per E-Mail oder "
                     "Nachricht um eine Zahlung auf ein anderes Konto als das auf der Rechnung."))


def shipping_section(legal: dict) -> dict | None:
    return section(ANCHORS["shipping"], "Versand und Lieferung",
                   p("**Herstellung und Versand:** Die Artikel werden einzeln für deine Bestellung gedruckt. Druck und Versand "
                     "übernimmt in unserem Auftrag die Printful-Gruppe (Printful); sie liefert direkt an die Lieferanschrift, "
                     "die du bei der Bestellung angibst."),
                   p("**Liefergebiet:** nur Österreich."),
                   p("**Lieferzeit:** Die Herstellung beginnt nach dem Zahlungseingang. Die voraussichtliche Lieferzeit steht vor "
                     "dem Absenden der Bestellung. [offen: übliche Dauer für Herstellung und Versand als Richtwert.] Sobald das "
                     "Paket unterwegs ist, bekommst du eine E-Mail, wenn vorhanden mit Sendungsnummer."),
                   p("**Versandkosten:** werden je Bestellung berechnet und vor dem Absenden angezeigt. Werden Artikel einer "
                     "Bestellung in mehreren Paketen geliefert, entstehen dir dadurch keine zusätzlichen Kosten."),
                   p("**Gefahrübergang:** Das Risiko für Verlust oder Beschädigung geht erst auf dich über, wenn die Ware an "
                     "dich oder eine von dir benannte Person übergeben wurde."),
                   p("**Nicht zustellbar:** Kommt ein Paket wegen einer falschen oder unvollständigen Anschrift zurück, melden wir "
                     "uns bei dir. [offen: wer die Kosten eines erneuten Versands trägt.]"))


def withdrawal_section(legal: dict) -> dict | None:
    club = _club(legal)
    address = ", ".join(address_lines(legal)) or "[Anschrift des Vereins]"
    return section(ANCHORS["withdrawal"], "Widerruf",
                   p("**Personalisierte Artikel sind vom Widerruf ausgenommen.** Artikel, die mit deinem Gamertag oder deiner "
                     "Vereinsnummer bedruckt werden, sind nach deinen Angaben angefertigt und eindeutig auf dich zugeschnitten. "
                     "Für sie besteht kein Rücktrittsrecht (§ 18 Abs. 1 Z 3 FAGG). Darauf weisen wir vor dem Absenden der "
                     "Bestellung noch einmal hin. Deine Rechte bei Mängeln (Gewährleistung) bleiben davon unberührt.",
                     "shop-withdrawal-personalized"),
                   p("**Artikel ohne Personalisierung:** Du kannst binnen 14 Tagen ohne Angabe von Gründen vom Vertrag "
                     "zurücktreten. Die Frist beginnt mit dem Tag, an dem du oder eine von dir benannte Person die Ware erhalten "
                     "hast; bei mehreren Paketen mit dem Erhalt des letzten. [offen: Ob Artikel, die erst nach der Bestellung "
                     "gedruckt werden, auch ohne Personalisierung als Anfertigung gelten.]"),
                   p(f"**So trittst du zurück:** Schicke uns eine eindeutige Erklärung (etwa per E-Mail an {_contact(legal)} oder "
                     f"per Brief an {club}, {address}). Du kannst dafür das Muster unten verwenden, musst aber nicht. Zur "
                     "Wahrung der Frist reicht es, die Erklärung vor Ablauf der 14 Tage abzuschicken."),
                   p("**Folgen:** Wir zahlen alle Zahlungen einschließlich der Standard-Versandkosten binnen 14 Tagen nach "
                     "Eingang deiner Erklärung zurück, auf demselben Weg (Überweisung). Wir dürfen die Rückzahlung verweigern, bis "
                     "die Ware zurück ist oder du die Rücksendung nachgewiesen hast. Schicke die Ware binnen 14 Tagen nach deiner "
                     "Erklärung zurück; die Kosten der Rücksendung trägst du. Für einen Wertverlust musst du nur aufkommen, wenn er "
                     "auf einen Umgang zurückgeht, der zum Prüfen von Beschaffenheit und Funktion nicht nötig war. "
                     "[offen: Rücksendeanschrift - Verein oder Printful.]"),
                   p("**Muster-Widerrufsformular** (nur ausfüllen und zurückschicken, wenn du vom Vertrag zurücktreten willst):"),
                   lst([
                       f"An: {club}, {address}",
                       ("Hiermit trete(n) ich/wir (*) von dem von mir/uns (*) abgeschlossenen Vertrag über den Kauf der folgenden "
                        "Waren (*) zurück:"),
                       "Bestellt am (*) / erhalten am (*):",
                       "Bestellnummer:",
                       "Name des/der Verbraucher(s):",
                       "Anschrift des/der Verbraucher(s):",
                       "Unterschrift des/der Verbraucher(s) (nur bei Mitteilung auf Papier):",
                       "Datum:",
                       "(*) Unzutreffendes streichen.",
                   ], "shop-withdrawal-form"))


def warranty_section(legal: dict) -> dict | None:
    return section(ANCHORS["warranty"], "Reklamation und Gewährleistung",
                   p("Es gilt die gesetzliche Gewährleistung nach dem Verbrauchergewährleistungsgesetz: zwei Jahre ab der "
                     "Übergabe. Zeigt sich ein Mangel im ersten Jahr, wird vermutet, dass er schon bei der Übergabe da war."),
                   p("**Was ein Mangel ist:** zum Beispiel ein Fehldruck, ein falscher oder falsch geschriebener Aufdruck gegenüber "
                     "deiner Bestellung, eine andere Größe oder Farbe als bestellt, ein Loch oder eine offene Naht. Kein Mangel "
                     "sind leichte Abweichungen der Farbe gegenüber dem Bildschirm und eine Größe, die zwar bestellt wurde, aber "
                     "nicht passt - die Maße stehen beim Artikel."),
                   p(f"**So reklamierst du:** Melde dich über {_contact(legal)} mit Bestellnummer, einer kurzen Beschreibung und "
                     "einem Foto vom Mangel. Bitte melde dich möglichst bald, damit wir beim Hersteller reklamieren können; deine "
                     "gesetzlichen Fristen verkürzt das nicht."),
                   p("**Was dann passiert:** Wir lassen den Artikel nach deiner Wahl neu herstellen oder verbessern, soweit das "
                     "möglich und nicht unverhältnismäßig ist; sonst erstatten wir den Preis ganz oder teilweise. Das kostet dich "
                     "nichts. Ob du den mangelhaften Artikel zurückschicken musst, sagen wir dir; die Kosten dafür tragen wir."),
                   p("**Transportschäden:** Ist ein Paket sichtbar beschädigt, hilft ein Foto bei der Annahme. Deine Rechte "
                     "verlierst du ohne Foto nicht."))


def privacy_section(legal: dict, *, draft: bool = DRAFT) -> dict | None:
    """Datenschutzangaben zum Shop. Steht in den Shop-Bedingungen und - sobald Mitglieder oder alle bestellen können -
    auch in der Datenschutzerklärung (``site_texts.privacy_page``). Abgestimmt auf ``DATA_PROTECTION.md``
    („Shop: wo welche Daten liegen“, #1731)."""
    title = "Datenschutz im Shop (Entwurf)" if draft else "Datenschutz im Shop"
    return section(ANCHORS["privacy"], title,
                   p("**Zweck und Rechtsgrundlage:** Für eine Bestellung verarbeiten wir die Angaben, die wir für Kaufvertrag, "
                     "Herstellung, Lieferung und Rechnung brauchen (Art. 6 Abs. 1 lit. b DSGVO), und bewahren Rechnungen so lange "
                     "auf, wie das Steuer- und Unternehmensrecht es verlangt (Art. 6 Abs. 1 lit. c DSGVO)."),
                   lst([
                       ("**Rechnungsanschrift und Name:** an der Bestellung auf dieser Website, bis du dein Konto löschst, und "
                        "an der Rechnung in der Vereinsverwaltung; die Rechnung bewahren wir sieben Jahre auf."),
                       ("**Lieferanschrift (Empfänger):** an der Bestellung auf dieser Website, bis du dein Konto löschst, und "
                        "beim Druck- und Versanddienstleister Printful, "
                        "der sie für den Versand braucht. Printful bekommt nur die Lieferanschrift, nicht die Rechnungsanschrift "
                        "und keine Kontodaten. [offen: Speicherdauer bei Printful, Vertrag zur Auftragsverarbeitung und "
                        "Grundlage für eine Übermittlung in Staaten außerhalb der EU.]"),
                       ("**Gamertag und Vereinsnummer:** nur bei personalisierten Artikeln. Sie werden auf den Artikel gedruckt "
                        "und stehen dafür in einer Druckdatei, die Printful zur Herstellung abruft. Die Vereinsnummer drucken wir "
                        "nur mit deiner ausdrücklichen Zustimmung bei der Bestellung. Gamertag und Vereinsnummer stehen nicht "
                        "auf der Rechnung. An der Bestellung bleiben sie, bis du dein Konto löschst."),
                       (f"**Druckdateien mit Gamertag oder Vereinsnummer** löschen wir {PRINT_FILE_RETENTION_DAYS} Tage, nachdem "
                        "die Bestellung abgeschlossen ist (zugestellt, zurückgeschickt, storniert oder abgelaufen)."),
                       ("**Warenkorb:** die gewählten Artikel und bei personalisierten Artikeln der Gamertag, bis du ihn leerst "
                        "oder dein Konto löschst. Änderst du ihn längere Zeit nicht, leeren wir ihn beim nächsten Öffnen."),
                       ("**Beträge, Artikel und Verlauf der Bestellung** bewahren wir für die Buchhaltung ohne Frist auf. "
                        "Löschst du dein Konto, entfernen wir daran Anschriften (bis auf das Land), Gamertag und Vereinsnummer; "
                        "der Rest bleibt ohne Bezug zu deiner Anschrift."),
                   ], "shop-privacy-list"),
                   p("Auskunft über deine Bestellungen bekommst du über den Datenexport im Konto. Alles Weitere zu deinen Rechten "
                     f"steht in der {link('Datenschutzerklärung', '/privacy')}."))


def shop_terms_page(legal: dict) -> dict:
    """Die Shop-Bedingungen als Rechtsseite - Seite ``shop`` im selben Format wie ``site_texts.legal_page``."""
    sections = [
        section("entwurf", "Entwurf", p(DRAFT_NOTICE, "shop-legal-draft")) if DRAFT else None,
        seller_section(legal),
        terms_section(legal),
        payment_section(legal),
        shipping_section(legal),
        withdrawal_section(legal),
        warranty_section(legal),
        privacy_section(legal),
        section("kontakt", "Kontakt", p(f"Fragen zu Bestellungen und zu diesen Bedingungen: {_contact(legal)}.")),
    ]
    return {
        "page": PAGE,
        "title": f"{TITLE} (Entwurf)" if DRAFT else TITLE,
        "intro": f"Bedingungen für Bestellungen im Vereinsshop von {_club(legal)}: Zahlung, Versand, Widerruf und Gewährleistung.",
        "updated_at": None,
        "version": VERSION,
        "draft": DRAFT,
        "legal_ready": legal.get("legal_ready") is not False,
        "sections": [s for s in sections if s],
    }
