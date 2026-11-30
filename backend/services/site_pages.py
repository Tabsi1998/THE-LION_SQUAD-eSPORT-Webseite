"""Seiten und Antworten in der Suche (#1237): wer „Mitgliedsbeitrag“, „Statuten“ oder „Kontakt“ sucht, findet die Seite.

Die Seiten stehen als feste Liste hier an einer Stelle (``PAGES``): Titel, Adresse, kurze Unterzeile, Stichwörter und für
wen. ``GET /api/search`` stellt die Seiten-Treffer vor alle anderen. Geschützte FAQ-Antworten (``faq_protected``) findet
die Suche mit denselben Rechten wie die FAQ; die öffentlichen Antworten sucht die Website selbst in ihrer fragen.json.

Für wen (``audience``):

- ``alle`` - jeder, auch ohne Konto;
- ``gast`` - nur ohne Anmeldung (Anmelden, Registrieren);
- ``angemeldet`` - mit Konto (Mein Bereich, Rechnungen, …);
- ``mitglied`` - Vereinsmitglieder wie bei allen Mitglieder-Inhalten (``sees_member_content``);
- ``kein_mitglied`` - alle außer Mitgliedern („Mitglied werden“ - wie im Fuß der Seite).

Seiten der Verwaltung stehen nicht in der Liste - dafür gibt es die Suche der Verwaltung. Eine unbekannte Stufe zählt als
gesperrt.

Gesucht wird ohne Groß-/Kleinschreibung und tolerant bei Umlauten: „Gebühr“, „Gebuehr“ und „Gebuhr“ finden dasselbe.
Jedes Wort der Suche muss der Anfang eines Worts aus Titel oder Stichwörtern sein. Treffer im Titel zählen mehr als in
den Stichwörtern, ein ganzer Treffer mehr als ein Wortanfang.
"""
from __future__ import annotations

import re
import unicodedata

AUDIENCES = ("alle", "gast", "angemeldet", "mitglied", "kein_mitglied")
_WORD = re.compile(r"[a-z0-9]+")
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _page(key: str, title: str, url: str, subtitle: str, keywords: str, audience: str = "alle") -> dict:
    return {"key": key, "title": title, "url": url, "subtitle": subtitle, "keywords": keywords, "audience": audience}


# Reihenfolge zählt bei gleich guten Treffern: wichtigere Seite zuerst (Vorstand vor den Vereinsdokumenten bei „Statuten“).
PAGES: tuple[dict, ...] = (
    _page("mitglied-werden", "Mitglied werden", "/membership/join", "Beitrag, Vorteile und Antrag",
          "mitgliedsbeitrag beitrag mitgliedschaft mitglied antrag beitreten beitritt aufnahme kosten verein", "kein_mitglied"),
    _page("vorstand", "Vorstand & Statuten", "/board", "Wer den Verein führt, Statuten als PDF",
          "vorstand statuten satzung obmann obfrau kassier schriftführer funktionen verein"),
    _page("kontakt", "Kontakt", "/contact", "Kontaktformular, E-Mail und Discord",
          "kontakt kontaktformular anfrage email e-mail mail nachricht schreiben ansprechpartner frage"),
    _page("discord", "Discord", "/contact#discord", "Einladung zu unserem Discord-Server",
          "discord einladung invite voice chat community server"),
    _page("rechnungen", "Rechnungen & Unterlagen", "/mein-bereich/rechnungen", "Rechnungen ansehen und bezahlen",
          "rechnung rechnungen bezahlen zahlung zahlen beleg quittung unterlagen", "angemeldet"),
    _page("mitgliedschaft", "Meine Mitgliedschaft", "/mein-bereich/mitgliedschaft", "Mitgliedsbeitrag, Mitgliedskarte, Austritt",
          "mitgliedschaft mitgliedsbeitrag beitrag mitgliedskarte mitgliedsnummer karte austritt", "angemeldet"),
    _page("vereinsdokumente", "Vereinsdokumente", "/mein-bereich/verein/dokumente", "Statuten, Protokolle und Formulare",
          "statuten protokolle protokoll formulare dokumente leitlinien", "mitglied"),
    _page("versammlungen", "Versammlungen", "/mein-bereich/verein/versammlungen", "Einladungen und Abstimmungen",
          "versammlung versammlungen generalversammlung abstimmung abstimmungen einladung", "mitglied"),
    _page("helferdienste", "Helferdienste", "/mein-bereich/verein/helfen", "Schichten bei Events übernehmen",
          "helferdienst helferdienste helfen helfer schicht dienst", "mitglied"),
    _page("mitgliedervorteile", "Mitgliedervorteile", "/mein-bereich/verein/vorteile", "Rabatte bei unseren Partnern",
          "vorteile mitgliedervorteile rabatt rabatte gutschein", "mitglied"),
    _page("interne-news", "Interne News", "/mein-bereich/verein/news", "Neuigkeiten nur für Mitglieder",
          "interne news intern neuigkeiten", "mitglied"),
    _page("anmelden", "Anmelden", "/login", "Rechnungen, Profil und Mitgliedschaft nach dem Anmelden",
          "anmelden login einloggen rechnung rechnungen profil passwort konto", "gast"),
    _page("registrieren", "Registrieren", "/register", "Kostenloses Konto anlegen",
          "registrieren konto anlegen account erstellen", "gast"),
    _page("kalender", "Kalender", "/calendar", "Alle Termine, auch als Abo",
          "kalender termine termin abo abonnieren ical"),
    _page("fast-lap", "Fast Lap", "/fastlap", "Rundenzeiten-Challenges",
          "fast lap fastlap f1 formel rundenzeit rundenzeiten bestzeit zeitenjagd rennen racing"),
    _page("jahreswertung", "Jahreswertung", "/seasons/current", "Punkte und Rangliste der laufenden Saison",
          "jahreswertung saison season rangliste ranking punkte wertung"),
    _page("server", "Server", "/servers", "Community- und Vereinsserver",
          "server gameserver spielserver"),
    _page("faq", "FAQ", "/faq", "Häufige Fragen und Anleitungen",
          "faq hilfe fragen anleitung anleitungen support"),
    _page("ueber-uns", "Über uns", "/about", "Wer wir sind und was wir spielen",
          "über uns about verein werte spiele"),
    _page("verein", "Verein", "/verein", "Was die Mitgliedschaft bietet",
          "verein mitgliedskarte vereinsleben"),
    _page("vereinsmitglieder", "Vereinsmitglieder", "/members", "Offizielle Vereinsprofile",
          "vereinsmitglieder mitglieder mitgliederverzeichnis"),
    _page("sponsoren", "Sponsoren", "/sponsors", "Wer uns unterstützt",
          "sponsoren sponsor unterstützer"),
    _page("partner", "Partner", "/partners", "Partner des Vereins",
          "partner kooperation"),
    _page("galerie", "Galerie", "/galerie", "Fotos von Turnieren und Events",
          "galerie fotos bilder album"),
    _page("liga", "Liga", "/liga", "Saisons, Spieltage und Tabellen",
          "liga ligen spieltag spieltage tabelle"),
    _page("datenschutz", "Datenschutz", "/privacy", "Datenschutzerklärung",
          "datenschutz datenschutzerklärung dsgvo privacy daten cookies"),
    _page("impressum", "Impressum", "/imprint", "Angaben zum Verein",
          "impressum zvr anschrift adresse offenlegung"),
    _page("nutzungsbedingungen", "Nutzungsbedingungen", "/terms", "Regeln für die Website",
          "nutzungsbedingungen agb bedingungen"),
    _page("status", "Status", "/status", "Läuft die Website gerade?",
          "status störung systemstatus"),
    _page("neu", "Neu auf der Website", "/neu", "Was sich zuletzt geändert hat",
          "neu neuigkeiten änderungen updates"),
    _page("mein-bereich", "Mein Bereich", "/mein-bereich", "Profil, Mitgliedschaft, Rechnungen und Konto",
          "mein bereich übersicht profil", "angemeldet"),
    _page("benachrichtigungen", "Benachrichtigungen", "/mein-bereich/benachrichtigungen", "Push, Mails und Ruhezeit",
          "benachrichtigungen push mails ruhezeit glocke", "angemeldet"),
    _page("konto", "Konto & Sicherheit", "/mein-bereich/konto", "Passwort, Zwei-Faktor und E-Mail",
          "konto sicherheit passwort zwei-faktor 2fa email e-mail", "angemeldet"),
    _page("nachrichten", "Nachrichten", "/messages", "Chats mit anderen Spielern",
          "nachrichten chat chats", "angemeldet"),
)


def _variants(text) -> tuple[str, str]:
    """Zwei Schreibweisen: Umlaute ausgeschrieben („gebuehr“) und ohne Punkte („gebuhr“) - klein, ohne Akzente."""
    value = unicodedata.normalize("NFC", str(text or "")).casefold()

    def strip(raw: str) -> str:
        return "".join(char for char in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(char))

    return strip(value.translate(_UMLAUTS)), strip(value)


def words(text) -> tuple[list[str], list[str]]:
    """Die Wörter eines Texts in beiden Schreibweisen."""
    expanded, stripped = _variants(text)
    return _WORD.findall(expanded), _WORD.findall(stripped)


def _word_score(needle: tuple[str, str], title: tuple[list[str], list[str]], extra: tuple[list[str], list[str]]) -> int:
    best = 0
    for scheme in (0, 1):
        word = needle[scheme]
        for haystack, exact, prefix in ((title[scheme], 6, 4), (extra[scheme], 3, 2)):
            for candidate in haystack:
                if candidate == word:
                    best = max(best, exact)
                elif candidate.startswith(word):
                    best = max(best, prefix)
    return best


def score(query: str, title: str, extra: str) -> int:
    """0 = kein Treffer. Sonst je Suchwort der beste Treffer; die ganze Suche als Titel gibt einen Zuschlag."""
    expanded, stripped = words(query)
    needles = [pair for pair in zip(expanded, stripped) if len(pair[0]) >= 2]
    if not needles:
        return 0
    title_words, extra_words = words(title), words(extra)
    total = 0
    for needle in needles:
        found = _word_score(needle, title_words, extra_words)
        if not found:
            return 0
        total += found
    if " ".join(expanded) == " ".join(title_words[0]):
        total += 10
    return total


def allowed(audience: str, access: dict[str, bool]) -> bool:
    signed_in = bool(access.get("angemeldet"))
    member = bool(access.get("mitglied"))
    return {
        "alle": True,
        "gast": not signed_in,
        "angemeldet": signed_in,
        "mitglied": member,
        "kein_mitglied": not member,
    }.get(audience, False)


def _ranked(rows, query: str, limit: int) -> list[tuple[int, dict]]:
    scored = [(score(query, title, extra), index, row) for index, (row, title, extra) in enumerate(rows)]
    hits = sorted((item for item in scored if item[0] > 0), key=lambda item: (-item[0], item[1]))
    return [(points, row) for points, _, row in hits[:limit]]


def search_pages(query: str, access: dict[str, bool], limit: int) -> list[dict]:
    """Seiten, die diese Person öffnen darf und die zur Suche passen - beste zuerst."""
    rows = [(page, page["title"], f"{page['subtitle']} {page['keywords']}") for page in PAGES if allowed(page["audience"], access)]
    return [row for _, row in _ranked(rows, query, limit)]


def search_answers(query: str, questions: list[dict], limit: int) -> list[dict]:
    """FAQ-Antworten, deren Frage oder Antwort zur Suche passt; Treffer in der Frage zählen mehr."""
    rows = [(question, question.get("frage") or "", question.get("antwort") or "") for question in questions]
    return [row for _, row in _ranked(rows, query, limit)]
