"""Themen des Kontaktformulars und ihre Wörter (#2252).

Ein Blatt-Modul ohne Importe: Die Kontakt-Routen und die Tickets (``services.tickets``) lesen beide daraus - so muss
kein Dienst nach oben in ``routes`` greifen.
"""

TOPIC_LABELS = {
    "general": "Allgemeine Anfrage",
    "membership": "Mitgliedschaft",
    # Aus „Meine Rechnungen“: stimmt etwas nicht, gibt es jetzt einen Weg zum Kassier (#2131).
    "invoice": "Rechnung",
    # „Interesse melden“ an einer offenen Vorstandsfunktion (#1252).
    "volunteer": "Mitarbeit im Verein",
    "tournament": "Turnier-Anfrage",
    "fastlap": "Fast-Lap-Anfrage",
    "sponsorship": "Sponsoring",
    "press": "Presse / Kooperation",
    "report_bug": "Fehler melden",
    "abuse": "Missbrauch / Beschwerde",
    "other": "Sonstiges",
}
