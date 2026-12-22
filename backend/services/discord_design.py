"""Gestaltung der Discord-Meldungen (#866): Vorlagen mit Platzhaltern, geprüft gegen Discords Grenzen.

Eine Vorlage ist ein Discord-Embed als JSON - Farbe, Autorzeile, Titel, Text, Felder, kleines Bild rechts
(``thumbnail``), großes Bild, Fußzeile mit Symbol, Zeitstempel - mit Platzhaltern in geschweiften Klammern
(``{streamer}``, ``{title}`` …). Was in ``[[ … ]]`` steht, erscheint nur, wenn jeder Platzhalter darin einen Wert hat
(„🎮 {game}[[ · seit {started}]]“). Dazu optional der Text über dem Kasten (``content``) und bei Listen die Darstellung
je Eintrag: als Zeile (``row``, ergibt ``{rows}``) oder als eigenes Feld (``row_field``). Gespeichert wird nur, was
vom eingebauten Standard abweicht (Einstellung ``discord_design``); „Standard wiederherstellen“ löscht die eigene
Fassung wieder.

Werte aus der Website (Stream-Titel, Namen) werden dort, wo Discord Markdown zeigt, entschärft: ein Titel mit ``**``
macht nichts fett, ``@everyone`` darin pingt niemanden. Erwähnen kann nur ``{role}`` im Text über dem Kasten, und nur
die eine gewählte Rolle (``allowed_mentions`` beim Senden).
"""
from __future__ import annotations

from services.club_name import CLUB_NAME
from services.brand_colors import BRAND_HEX, BRAND_INT, is_legacy_brand
from services import discord_emojis
from services.discord_style import wording_problems
import copy
import re
from datetime import datetime
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from models import now_utc
from services.svg_logo import raster_url
from services.date_text import as_utc, format_moment

SETTINGS_ID = "discord_design"
VIENNA = ZoneInfo("Europe/Vienna")
PLACEHOLDER_RE = re.compile(r"\{([a-z_]+)\}")
# Leerraum und Trennpunkte am Stück (#1408): ein Lauf mit zwei oder mehr Punkten wird zu einem „ · “.
DOT_RUN_RE = re.compile(r"[\s·]+")
COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")
MASS_MENTION_RE = re.compile(r"@(everyone|here)\b")
LIMITS = {"content": 2000, "title": 256, "description": 4096, "field_name": 256, "field_value": 1024, "fields": 25,
          "footer": 2048, "author": 256, "total": 6000}
TEMPLATE_KEYS = ("content", "color", "author", "title", "url", "description", "fields", "thumbnail", "image", "footer",
                 "timestamp", "rows", "row", "row_field", "empty", "max_rows")
SLOT_LABELS = {"content": "Text über dem Kasten", "title": "Titel", "url": "Link des Titels", "description": "Text",
               "author.name": "Autorzeile", "author.url": "Link der Autorzeile", "author.icon_url": "Bild der Autorzeile",
               "thumbnail.url": "Bild rechts", "image.url": "großes Bild", "footer.text": "Fußzeile", "footer.icon_url": "Symbol der Fußzeile",
               "row": "Zeile je Eintrag", "row_field.name": "Feldname je Eintrag", "row_field.value": "Feldinhalt je Eintrag",
               "empty": "Text ohne Einträge", "color": "Farbe"}
URL_SLOTS = ("url", "author.url", "author.icon_url", "thumbnail.url", "image.url", "footer.icon_url")

# Platzhalter, die jede Vorlage kennt: (Erklärung, Art, Beispiel). Arten: text (wird entschärft), url, raw, color.
COMMON = {
    "site": ("Adresse der Website", "url", "{origin}"),
    "club": ("Vereinsname", "text", CLUB_NAME),
    "logo": ("Vereinslogo als Bild", "url", "{origin}/assets/brand/tls-favicon.png"),
    "now": ("Jetzt, z. B. 03.10.2026, 20:12 Uhr", "text", "03.10.2026, 20:12 Uhr"),
}

STREAM = {
    "streamer": ("Name (Gamertag im Mitgliederprofil)", "text", "TheLostFriday"),
    "login": ("Twitch-Name", "text", "thelostfriday"),
    "title": ("Titel des Streams", "text", "Irgendwie? Irgendwo? Aniimo!"),
    "game": ("Spiel", "text", "Aniimo"),
    "viewers": ("Zuschauer gerade", "text", "4"),
    "url": ("Link zum Stream", "url", "https://twitch.tv/thelostfriday"),
    "preview": ("Vorschaubild des Streams (wird bei jeder Aktualisierung neu geladen)", "url", "{origin}/assets/brand/og-default.png"),
    "avatar": ("Bild aus dem Mitgliederprofil", "url", "{origin}/assets/brand/tls-mascot.png"),
    "started": ("Beginn, z. B. 19:15 Uhr", "text", "19:15 Uhr"),
    "profile": ("Link zum Mitgliederprofil", "url", "{origin}/members/thelostfriday"),
    "platform": ("Plattform", "text", "Twitch"),
}

KINDS: dict[str, dict] = {
    "stream_live": {
        "label": "Stream gestartet", "group": "Streams",
        "hint": "Je Stream eine Meldung, sobald jemand aus dem Verein live geht. Zuschauer und Vorschaubild werden alle zehn Minuten aktualisiert.",
        "placeholders": {**STREAM, "role": ("Erwähnung der gewählten Rolle – pingt nur im Text über dem Kasten", "raw", "@Stream-Ping")},
        "default": {
            "content": "🔴 **{streamer}** ist jetzt live auf {platform}! {role}",
            "color": "#9146FF",
            "author": {"name": "{streamer}", "url": "{profile}", "icon_url": "{avatar}"},
            "title": "{title}",
            "url": "{url}",
            "fields": [{"name": "Spiel", "value": "{game}", "inline": True}, {"name": "Zuschauer", "value": "{viewers}", "inline": True}],
            "thumbnail": {"url": "{avatar}"},
            "image": {"url": "{preview}"},
            "footer": {"text": "{platform}[[ · live seit {started}]]", "icon_url": "{logo}"},
            "timestamp": True,
        },
    },
    "stream_ended": {
        "label": "Stream beendet", "group": "Streams",
        "hint": "So wird die Meldung, wenn der Stream vorbei ist (oder sie verschwindet – Einstellung bei den Stream-Meldungen).",
        "placeholders": {**STREAM, "duration": ("Dauer, z. B. 2 Std. 14 Min.", "text", "2 Std. 14 Min."),
                         "peak": ("Höchste Zuschauerzahl", "text", "12")},
        "default": {
            "content": "⚫ **{streamer}** war live auf {platform}.",
            "color": "#4E5058",
            "author": {"name": "{streamer}", "url": "{profile}", "icon_url": "{avatar}"},
            "title": "{title}",
            "url": "{url}",
            "description": "[[War {duration} live]][[ · bis zu {peak} Zuschauer]]",
            "fields": [{"name": "Spiel", "value": "{game}", "inline": True}],
            "thumbnail": {"url": "{avatar}"},
            "footer": {"text": "{platform} · Stream beendet", "icon_url": "{logo}"},
            "timestamp": True,
        },
    },
    "live": {
        "label": "Antwort auf /wer-streamt", "group": "Streams", "list": True, "max_rows": 10,
        "hint": "Was /wer-streamt antwortet – sieht nur, wer fragt. Ein Eintrag je Stream.",
        "placeholders": {},
        "row_placeholders": {key: STREAM[key] for key in ("streamer", "login", "title", "game", "viewers", "url", "preview", "avatar", "started", "profile", "platform")},
        "default": {
            "color": "#9146FF",
            "title": "🔴 Live jetzt",
            "url": "{site}/#live",
            "description": "{rows}",
            "rows": "fields",
            "row_field": {"name": "🔴 {streamer} · {viewers} Zuschauer", "value": "[{title}]({url})\n🎮 {game}[[ · seit {started}]]", "inline": False},
            "empty": "Gerade streamt niemand – schau später wieder vorbei.",
            "max_rows": 10,
            "thumbnail": {"url": "{logo}"},
            "footer": {"text": "Stand: {now}", "icon_url": "{logo}"},
        },
    },
    "events": {
        "label": "Nächste Events und Turniere", "group": "Angeheftete Einbettungen", "list": True, "max_rows": 5,
        "hint": "Die angeheftete Übersicht der nächsten Termine aus dem Kalender der Website.",
        "placeholders": {},
        "row_placeholders": {
            "icon": ("📅 Event, 🏆 Turnier, 🏁 Fast Lap Challenge", "text", "🏆"),
            "date": ("Datum und Uhrzeit, z. B. Sa, 03.10.2026 · 18:00 Uhr", "text", "Sa, 03.10.2026 · 18:00 Uhr"),
            "name": ("Name des Termins", "text", "Sommer-Cup"),
            "link": ("Link zur Seite des Termins", "url", "{origin}/tournaments/sommer-cup"),
            "kind": ("Event, Turnier oder Fast Lap Challenge", "text", "Turnier"),
            "state": ("Stand der Anmeldung, z. B. Anmeldung offen", "text", "Anmeldung offen"),
        },
        "default": {
            "color": BRAND_HEX,
            "title": "📅 Nächste Events und Turniere",
            "url": "{site}/calendar",
            "description": "{rows}",
            "rows": "fields",
            "row_field": {"name": "{icon} {date}", "value": "**[{name}]({link})**\n{kind}[[ · {state}]]", "inline": False},
            "empty": "Nichts geplant – Termine folgen.",
            "max_rows": 5,
            "thumbnail": {"url": "{logo}"},
            "footer": {"text": "Stand: {now} · alle Termine im Kalender", "icon_url": "{logo}"},
        },
    },
    "ranking": {
        "label": "Rangliste", "group": "Angeheftete Einbettungen", "list": True, "max_rows": 10,
        "hint": "Die angeheftete Jahreswertung der laufenden Saison.",
        "placeholders": {"season": ("Name der Saison", "text", "Saison 2026"), "season_url": ("Link zur Saison", "url", "{origin}/seasons/2026")},
        "row_placeholders": {
            "medal": ("🥇, 🥈, 🥉 – ab Platz 4 die Zahl", "text", "🥇"),
            "rank": ("Platz", "text", "1"),
            "name": ("Name", "text", "Paula"),
            "points": ("Punkte", "text", "120,5"),
            "rang_emoji": ("Emoji des Löwenrangs der Person – leer ohne öffentliches Profil oder ohne das Emoji am Server", "raw", "{emoji:rang_06_goldmaehne}"),
        },
        "default": {
            "color": "#FFD700",
            "title": "🏆 Rangliste – {season}",
            "url": "{season_url}",
            "description": "{rows}",
            "rows": "lines",
            "row": "{medal} {rang_emoji} **{name}** — {points} Punkte",
            "empty": "Noch keine Punkte vergeben.",
            "max_rows": 10,
            "thumbnail": {"url": "{logo}"},
            "footer": {"text": "Stand: {now}", "icon_url": "{logo}"},
        },
    },
    "achievement_week": {
        "label": "Erfolg der Woche", "group": "Angeheftete Einbettungen",
        "hint": "Die seltenste Freischaltung der letzten Woche – nur Personen mit öffentlichem Profil. Das Teilen-Bild mit der "
                "Medaille steht immer als großes Bild darunter; „image“: false schaltet es ab.",
        "image_by_default": True,
        "placeholders": {
            "achievement": ("Name des Erfolgs", "text", "Eiserner Löwe"),
            "description": ("Beschreibung des Erfolgs", "text", "365 Tage in Folge angemeldet."),
            "person": ("Wer ihn freigeschaltet hat", "text", "Paula"),
            "rang_emoji": ("Emoji des Löwenrangs der Person – leer ohne das Emoji am Server", "raw", "{emoji:rang_06_goldmaehne}"),
            "material": ("Material, z. B. Gold", "text", "Diamant"),
            "rarity": ("Seltenheit, z. B. 0,4 % – nur diese Person", "text", "0,4 % – nur diese Person"),
            "group": ("Gruppe des Erfolgs", "text", "Treue"),
            "link": ("Link zum Profil oder zu den Erfolgen", "url", "{origin}/achievements"),
            "avatar": ("Profilbild der Person", "url", "{origin}/assets/brand/tls-mascot.png"),
            "material_color": ("Farbe des Materials", "color", "#B9F2FF"),
            # Erfolge neu, Stufe 5 (#2743): das Teilen-Bild mit der echten Medaille - dasselbe wie auf der Teilen-Seite.
            "image": ("Teilen-Bild mit der Medaille", "url", "{origin}/assets/brand/og-default.png"),
        },
        "default": {
            "color": "{material_color}",
            "author": {"name": "🏅 Erfolg der Woche"},
            "title": "{achievement}",
            "url": "{link}",
            "description": "{description}",
            "fields": [{"name": "Freigeschaltet von", "value": "{rang_emoji} {person}", "inline": True},
                       {"name": "Material", "value": "{material}", "inline": True},
                       {"name": "Seltenheit", "value": "{rarity}", "inline": True}],
            "thumbnail": {"url": "{avatar}"},
            "image": {"url": "{image}"},
            "footer": {"text": "{group} · Stand: {now}", "icon_url": "{logo}"},
        },
    },
}
# Meldungen (#866 Teil 2): News, Events und Turniere - Werte aus discord_announcements (*_values), dieselben wie gesendet.
AUDIENCE = ("Für wen: leer bei öffentlich, sonst „nur für Mitglieder“", "text", "")
TOURNAMENT = {
    "title": ("Name des Turniers", "text", "Sommer-Cup"),
    "status": ("Stand, z. B. Anmeldung offen", "text", "Anmeldung offen"),
    "status_color": ("Farbe des Stands", "color", "#00FF88"),
    "link": ("Link zum Turnier", "url", "{origin}/tournaments/sommer-cup"),
    "spiel_emoji": ("Emoji des Spiels (am Spiel eingetragen, sonst game_<kurzname>) – leer ohne das Emoji am Server", "raw", "{emoji:game_rl}"),
    "status_emoji": ("Emoji zum Stand: Anmeldung offen, live – sonst leer", "raw", "{emoji:anmeldung_offen}"),
}
KINDS.update({
    "news": {
        "label": "News", "group": "Meldungen",
        "hint": "Sobald eine News veröffentlicht ist – öffentliche in „News“, solche nur für Mitglieder im Mitgliederkanal. Interne News gehen "
                "ohne Text an den Vorstand; dafür gibt es keine Vorlage.",
        "placeholders": {
            "title": ("Titel der News", "text", "Neuer Vereinsrekord bei der LAN"),
            "text": ("Anrisstext (bis 400 Zeichen)", "text", "120 Leute, 14 Turniere – ein Wochenende zum Merken."),
            "link": ("Link zur News", "url", "{origin}/news/vereinsrekord"),
            "image": ("Titelbild der News", "url", "{origin}/assets/brand/og-default.png"),
            "audience": AUDIENCE,
        },
        "default": {
            "color": BRAND_HEX,
            "author": {"name": "{club} · News", "url": "{site}/news", "icon_url": "{logo}"},
            "title": "📰 {title}",
            "url": "{link}",
            "description": "{text}",
            "image": {"url": "{image}"},
            "footer": {"text": "{club}[[ · {audience}]]", "icon_url": "{logo}"},
            "timestamp": True,
        },
    },
    "event": {
        "label": "Event", "group": "Meldungen",
        "hint": "Sobald ein Event veröffentlicht ist – öffentliche in „Events und Turniere“, solche nur für Mitglieder im Mitgliederkanal. Interne "
                "Events gehen ohne Text an den Vorstand.",
        "placeholders": {
            "name": ("Name des Events", "text", "LAN-Party im Vereinsheim"),
            "text": ("Kurzbeschreibung (bis 400 Zeichen)", "text", "Zwei Tage zocken, Turniere und Pizza."),
            "when": ("Wann, z. B. Sa 10. Oktober · 18:00 – So 11. Oktober", "text", "Sa 10. Oktober · 18:00 – So 11. Oktober"),
            "where": ("Wo", "text", "Vereinsheim, Telfs"),
            "registration_until": ("Anmeldung bis (nur mit Anmeldung)", "text", "Do 8. Oktober · 23:59"),
            "places": ("Plätze (nur mit Anmeldung)", "text", "24"),
            "link": ("Link zum Event", "url", "{origin}/events/lan-party"),
            "image": ("Bild des Events", "url", "{origin}/assets/brand/og-default.png"),
            "audience": AUDIENCE,
        },
        "default": {
            "color": BRAND_HEX,
            "author": {"name": "{club} · Event", "url": "{site}/events", "icon_url": "{logo}"},
            "title": "📅 {name}",
            "url": "{link}",
            "description": "[[{emoji:event} {text}]]",
            "fields": [{"name": "Wann", "value": "{when}", "inline": True}, {"name": "Wo", "value": "{where}", "inline": True},
                       {"name": "Anmeldung bis", "value": "{registration_until}", "inline": True}, {"name": "Plätze", "value": "{places}", "inline": True}],
            "image": {"url": "{image}"},
            "footer": {"text": "{club}[[ · {audience}]]", "icon_url": "{logo}"},
            "timestamp": True,
        },
    },
    "tournament": {
        "label": "Turnier: Ankündigung", "group": "Meldungen",
        "hint": "Die erste Meldung eines Turniers im Kanal (meist „Anmeldung offen“) – darunter öffnet der Bot den Thread des Turniers.",
        "placeholders": {
            **TOURNAMENT,
            "text": ("Beschreibung des Turniers", "text", "Das Vereinsturnier der Saison."),
            "game": ("Spiel", "text", "Rocket League"),
            "format": ("Format", "text", "Double Elimination"),
            "participants": ("Teilnehmer, z. B. max. 16", "text", "max. 16"),
            "banner": ("Banner des Turniers", "url", "{origin}/assets/brand/og-default.png"),
            "game_logo": ("Logo des Spiels", "url", "{origin}/assets/brand/tls-favicon.png"),
        },
        "default": {
            "color": "{status_color}",
            "author": {"name": "{club} · Turnier", "url": "{site}/tournaments", "icon_url": "{logo}"},
            "title": "🏆 {title} · {status}",
            "url": "{link}",
            "description": "{status_emoji} [[{emoji:turnier} {text}]]",
            "fields": [{"name": "Spiel", "value": "{spiel_emoji} {game}", "inline": True}, {"name": "Format", "value": "{format}", "inline": True},
                       {"name": "Teilnehmer", "value": "{participants}", "inline": True}],
            "thumbnail": {"url": "{game_logo}"},
            "image": {"url": "{banner}"},
            "footer": {"text": "{club}", "icon_url": "{logo}"},
            "timestamp": True,
        },
    },
    "tournament_thread": {
        "label": "Turnier: im Thread", "group": "Meldungen",
        "hint": "Alles nach der Ankündigung, kurz im Thread des Turniers: Check-in offen, jetzt live, beendet, Ergebnisse veröffentlicht.",
        "placeholders": {**TOURNAMENT, "line": ("Der Satz zum Stand", "text", "Jetzt einchecken – bis 12.10.2026, 17:45 Uhr: auf der Turnierseite oder in der App.")},
        "default": {
            "color": "{status_color}",
            "title": "🏆 {title} · {status}",
            "url": "{link}",
            "description": "{status_emoji} {line}",
            "footer": {"text": "{club}", "icon_url": "{logo}"},
            "timestamp": True,
        },
    },
})
# Aufstiegs-Meldung (#2238): neue Löwenränge, gesammelt je zehn Minuten - ein Eintrag je Person (services/discord_rank_ups.py).
KINDS["rank_up"] = {
    "label": "Löwenrang: Aufstieg", "group": "Meldungen", "list": True, "max_rows": 20,
    "hint": "Wenn jemand in einen neuen Löwenrang aufsteigt – mehrere Aufstiege innerhalb von zehn Minuten in einer Meldung, ohne Ping. Nur "
            "öffentliche Profile, die „Aufstiege im Discord melden“ nicht abgewählt haben. Ab Rang 6 hängt der Bot den Server-Sticker „TLS Pokal“ an.",
    "placeholders": {},
    "row_placeholders": {
        "name": ("Name der Person", "text", "Paula"),
        "rang_name": ("Name des neuen Löwenrangs", "text", "Goldmähne"),
        "rang_emoji": ("Emoji des neuen Löwenrangs – leer ohne das Emoji am Server", "raw", "{emoji:rang_06_goldmaehne}"),
        "level": ("Erreichtes Level", "text", "25"),
    },
    "default": {
        "color": "#FFD700",
        "title": "🦁 Neuer Löwenrang",
        "description": "{rows}",
        "rows": "lines",
        "row": "GG **{name}** – ab heute {rang_emoji} **{rang_name}**! (Level {level})",
        "empty": "Gerade ist niemand aufgestiegen.",
        "max_rows": 20,
        "footer": {"text": "{club} · Löwenrang", "icon_url": "{logo}"},
        "timestamp": True,
    },
}
# Spiel-Ränge aus den Rangfragen (#2243): wählt jemand am Server einen höheren Rang, eine kurze Meldung in Community
# dieses Servers (services/discord_game_ranks.py).
KINDS["game_rank"] = {
    "label": "Spiel-Rang gewählt", "group": "Meldungen",
    "hint": "Wenn jemand am Server unter „Kanäle & Rollen“ einen höheren Spiel-Rang wählt – im Community-Kanal dieses Servers, ohne Ping. "
            "Je Server unter „Server“ einschaltbar. Ein tieferer Rang meldet nichts.",
    "placeholders": {
        "name": ("Anzeigename am Server", "text", "Paula"),
        "spiel": ("Spiel", "text", "Valorant"),
        "rang": ("Gewählter Rang", "text", "Radiant"),
        "rang_emoji": ("Rang-Emoji des Servers – bei den obersten zwei Rängen das animierte, leer ohne Emoji", "raw", "{emoji:V_Rank_Radiant_anim}"),
    },
    "default": {
        "color": BRAND_HEX,
        "title": "🎮 Neuer Spiel-Rang",
        "description": "{rang_emoji} **{name}** ist jetzt **{spiel} {rang}**!",
        "footer": {"text": "{club} · Spiel-Ränge", "icon_url": "{logo}"},
    },
}
# Begrüßung und Abschied je Server (#2253, MEE6 ablösen Teil 2): Karte im Kanal und/oder als Direktnachricht -
# der Text je Server steht unter „Server“, die Karte drumherum hier (services/discord_greeting.py).
GREETING = {
    "user": ("Erwähnung der Person – pingt in der Karte niemanden; in der Direktnachricht der Name", "raw", "@Paula"),
    "name": ("Anzeigename am Server", "text", "Paula"),
    "server": ("Name des Servers", "text", CLUB_NAME),
    "anzahl": ("Mitglieder am Server, z. B. 1.234", "text", "1.234"),
    "avatar": ("Profilbild am Discord", "url", "{origin}/assets/brand/tls-mascot.png"),
    "text": ("Text dieses Servers (unter „Server“ eingestellt, mit {user}, {name}, {server}, {anzahl} und {emoji:name})", "raw",
             "Schön, dass du da bist, @Paula! 🦁"),
}
KINDS["welcome_card"] = {
    "label": "Begrüßung", "group": "Begrüßung",
    "hint": "Wenn jemand einem Server beitritt – im gewählten Kanal, als Direktnachricht oder beides, je Server unter „Server“ "
            "einschaltbar. Niemand wird gepingt, Bots werden nicht begrüßt, wer binnen zehn Minuten wiederkommt, nicht doppelt. "
            "Darunter immer „Kanäle & Rollen“ und je nach Konto „Konto verknüpfen“ oder Löwenrang und Vereinsrolle.",
    "placeholders": {
        **GREETING,
        "hinweis": ("Fester Hinweis: Kanäle & Rollen öffnen und Konto verknüpfen – bei verknüpften Konten Löwenrang und Vereinsrolle",
                    "raw", "Wähle unter „Kanäle & Rollen“ deine Spiele. Verknüpfe dein Konto auf lionsquad.at."),
    },
    "default": {
        "color": BRAND_HEX,
        "author": {"name": "{server}", "icon_url": "{logo}"},
        "title": "Willkommen, {name}!",
        "description": "{text}",
        "thumbnail": {"url": "{avatar}"},
        "fields": [{"name": "Mitglied Nr.", "value": "{anzahl}", "inline": True},
                   {"name": "So geht's los", "value": "{hinweis}", "inline": False}],
        "footer": {"text": "{club}", "icon_url": "{logo}"},
        "timestamp": True,
    },
}
KINDS["farewell_card"] = {
    "label": "Abschied", "group": "Begrüßung",
    "hint": "Wenn jemand einen Server verlässt – nur im Kanal der Begrüßung und nur, wo „Abschied“ an ist. Kein Ping.",
    "placeholders": {**GREETING, "text": ("Abschiedstext dieses Servers (unter „Server“ eingestellt)", "raw", "Paula hat uns verlassen. Bis bald!")},
    "default": {
        "color": "#4E5058",
        "author": {"name": "{server}", "icon_url": "{logo}"},
        "title": "👋 Bis bald, {name}",
        "description": "{text}",
        "thumbnail": {"url": "{avatar}"},
        "footer": {"text": "{club} · jetzt {anzahl} Mitglieder", "icon_url": "{logo}"},
        "timestamp": True,
    },
}
# Angepinnter Hinweis „So verknüpfst du dein Konto“ (#2240): einmal je Server im Kanal der Begrüßung, mit Knopf zu Profil → Socials
# (services/discord_link_pin.py, ausgelöst unter Verbindungen → Discord → Server).
KINDS["link_hint"] = {
    "label": "Konto verknüpfen (angepinnt)", "group": "Begrüßung",
    "hint": "Einmal je Server im Kanal der Begrüßung, vom Bot angepinnt – ausgelöst unter „Server“. Darunter der Knopf „Konto verknüpfen“.",
    "placeholders": {"server": ("Name des Servers", "text", CLUB_NAME)},
    "default": {
        "color": BRAND_HEX,
        "author": {"name": "{server}", "icon_url": "{logo}"},
        "title": "🔗 So verknüpfst du dein Konto",
        "description": "Verknüpfe dein Discord-Konto einmal mit deinem Konto auf der Website – dann bekommst du deine Rang-Rolle am "
                       "Server, sammelst Erfolge und XP fürs Mitmachen und meldest dich direkt hier im Discord zu Turnieren und Events an.",
        "fields": [{"name": "So geht's", "value": "1. Knopf „Konto verknüpfen“ drücken und auf der Website anmelden.\n"
                                                  "2. Bei Discord „Autorisieren“ wählen.\n"
                                                  "3. Fertig – deine Rolle kommt in den nächsten Minuten.", "inline": False}],
        "footer": {"text": "{club}", "icon_url": "{logo}"},
    },
}
FALLBACK_COLORS = {"stream_live": 0x9146FF, "stream_ended": 0x4E5058, "live": 0x9146FF, "events": BRAND_INT, "ranking": 0xFFD700, "achievement_week": 0xA66BFF,
                   "news": BRAND_INT, "event": BRAND_INT, "tournament": BRAND_INT, "tournament_thread": BRAND_INT, "rank_up": 0xFFD700,
                   "game_rank": BRAND_INT, "welcome_card": BRAND_INT, "farewell_card": 0x4E5058, "link_hint": BRAND_INT}


# ---------------------------------------------------------------- Platzhalter

def placeholders(kind: str) -> dict[str, tuple[str, str, str]]:
    """Alle Platzhalter einer Art: gemeinsame, eigene und - bei Listen - die je Eintrag samt ``{rows}``."""
    spec = KINDS[kind]
    out = {**COMMON, **spec.get("placeholders", {})}
    if spec.get("list"):
        out["rows"] = ("Die Einträge als Zeilen – oder der Text ohne Einträge", "raw", "")
        out.update(spec.get("row_placeholders", {}))
    return out


def placeholder_rows(kind: str) -> set[str]:
    return set(KINDS[kind].get("row_placeholders", {}))


def placeholder_list(kind: str, origin: str) -> list[dict]:
    """Für den Editor: Name, Erklärung, Beispiel - und ob er nur je Eintrag gilt."""
    rows = placeholder_rows(kind)
    out = [{"name": name, "text": text, "kind": kind_, "sample": sample.replace("{origin}", origin), "row": name in rows}
           for name, (text, kind_, sample) in placeholders(kind).items()]
    out.append({"name": "emoji:name", "text": "Server-Emoji per Name, z. B. {emoji:turnier} – je Server eingesetzt, fehlt es dort, bleibt die Stelle leer. "
                                              "Nicht in Autorzeile und Fußzeile.", "kind": "emoji", "sample": "{emoji:turnier}", "row": False})
    return out


def escape_markdown(value: str) -> str:
    """Discords Markdown entschärfen, Erwähnungen unschädlich machen - für Werte aus der Website."""
    text = re.sub(r"([\\*_~`|\[\]<])", r"\\\1", str(value))
    return MASS_MENTION_RE.sub(lambda match: "@​" + match.group(1), text)


def _optional_parts(text: str, keep) -> str:
    r"""Teile in ``[[ … ]]`` (#1408): ``keep(inhalt)`` sagt, was an ihrer Stelle steht. Ein Teil reicht von „[[“ bis
    zum nächsten „]]“ mit mindestens einem Zeichen dazwischen - wie früher ``re.sub(r"\[\[(.+?)\]\]", …, flags=re.S)``,
    nur in einem Durchgang: ein langer Text voller „[[“ ohne „]]“ brauchte vorher quadratisch lange."""
    parts, pos = [], 0
    while (start := text.find("[[", pos)) >= 0:
        end = text.find("]]", start + 3)
        if end < 0:  # kein „]]“ mehr dahinter - dann auch hinter keinem späteren „[[“
            break
        parts.append(text[pos:start] + keep(text[start + 2:end]))
        pos = end + 2
    parts.append(text[pos:])
    return "".join(parts)


def fill(text, values: dict, kinds: dict, *, escape: bool) -> str:
    """Platzhalter ersetzen. Unbekannte und leere Werte werden zu nichts; ein Teil in ``[[ … ]]`` fällt ganz weg,
    sobald einer seiner Platzhalter leer ist."""
    def optional(inner):
        return "" if any(not str(values.get(name) or "").strip() for name in PLACEHOLDER_RE.findall(inner)) else inner

    def replace(match):
        name = match.group(1)
        value = values.get(name)
        if value is None:
            return ""
        value = str(value)
        if kinds.get(name, "text") != "text":
            return value
        # Ein Wert aus der Website setzt kein Server-Emoji ein (#2239) - nur die Vorlage selbst.
        value = discord_emojis.neutralize(value)
        return escape_markdown(value) if escape else value
    return PLACEHOLDER_RE.sub(replace, _optional_parts(str(text or ""), optional))


def _without_empty_links(line: str) -> str:
    r"""Leere Links „[](…)“ fallen weg, jeweils bis zur nächsten „)“ (#1408) - wie früher
    ``re.sub(r"\[\]\([^)]*\)", "", line)``, nur in einem Durchgang."""
    parts, pos = [], 0
    while (start := line.find("[](", pos)) >= 0:
        end = line.find(")", start + 3)
        if end < 0:  # keine „)“ mehr dahinter - dann auch hinter keinem späteren „[](“
            break
        parts.append(line[pos:start])
        pos = end + 1
    parts.append(line[pos:])
    return "".join(parts)


def _without_edge_dots(line: str) -> str:
    r"""Ein Trennpunkt ganz vorne und einer ganz hinten fallen samt Leerraum weg (#1408) - wie früher
    ``re.sub(r"^\s*·\s*|\s*·\s*$", "", line)``, nur ohne das Rückwärtssuchen in langem Leerraum."""
    head = line.lstrip()
    if head.startswith("·"):
        line = head[1:].lstrip()
    tail = line.rstrip()
    if tail.endswith("·"):
        line = tail[:-1].rstrip()
    return line


def tidy(text: str) -> str:
    """Was nach leeren Platzhaltern übrig bleibt: leere Links, Trennpunkte am Rand oder doppelt, leere Fettung."""
    lines = []
    for line in str(text or "").split("\n"):
        line = _without_empty_links(line)
        line = line.replace("****", "")
        line = DOT_RUN_RE.sub(lambda run: " · " if run.group().count("·") >= 2 else run.group(), line)
        line = _without_edge_dots(line)
        line = re.sub(r"\s{2,}", " ", line).strip()
        lines.append(line)
    return "\n".join(lines).strip()


def public_url(value: str) -> str | None:
    """Nur volle http(s)-Adressen - Discord lehnt alles andere ab (und zeigt kein Bild aus dem Heimnetz). Ein
    hochgeladenes SVG-Logo kommt als seine PNG-Fassung (#1952), Discord zeigt kein SVG."""
    text = str(value or "").strip()
    parsed = urlparse(text)
    if parsed.scheme in ("http", "https") and parsed.netloc and " " not in text:
        return raster_url(text)[:2048]
    return None


def parse_color(value, fallback: int) -> int:
    # Eine gespeicherte Vorlage mit dem alten Standard bekommt die Vereinsfarbe (#2729, services/brand_colors.py).
    if is_legacy_brand(value):
        return BRAND_INT
    if isinstance(value, int) and 0 <= value <= 0xFFFFFF:
        return value
    match = COLOR_RE.match(str(value or "").strip())
    return int(match.group(1), 16) if match else fallback


# ---------------------------------------------------------------- Rendern

def render(kind: str, template: dict, values: dict, rows: list[dict] | None = None, *, now: datetime | None = None) -> dict:
    """Vorlage + Werte → ``{"content": str | None, "embed": dict}`` so, wie Discord es annimmt."""
    spec = KINDS[kind]
    kinds = {name: entry[1] for name, entry in placeholders(kind).items()}
    values = dict(values or {})
    current = now or now_utc()
    template = template if isinstance(template, dict) else {}
    row_fields: list[dict] = []
    if spec.get("list"):
        try:
            max_rows = max(1, min(LIMITS["fields"], int(template.get("max_rows") or spec.get("max_rows") or 10)))
        except (TypeError, ValueError):
            max_rows = spec.get("max_rows") or 10
        items = list(rows or [])[:max_rows]
        empty = tidy(fill(template.get("empty"), values, kinds, escape=True))
        if template.get("rows") == "fields":
            shape = template.get("row_field") if isinstance(template.get("row_field"), dict) else {}
            for item in items:
                merged = {**values, **item}
                name = tidy(fill(shape.get("name"), merged, kinds, escape=False))[:LIMITS["field_name"]]
                value = tidy(fill(shape.get("value"), merged, kinds, escape=True))[:LIMITS["field_value"]]
                if name and value:
                    row_fields.append({"name": name, "value": value, "inline": bool(shape.get("inline", False))})
            values["rows"] = "" if row_fields else empty
        else:
            lines = [tidy(fill(template.get("row"), {**values, **item}, kinds, escape=True)) for item in items]
            values["rows"] = "\n".join(line for line in lines if line) or empty

    embed: dict = {"color": parse_color(fill(template.get("color"), values, kinds, escape=False) if isinstance(template.get("color"), str) else template.get("color"),
                                        FALLBACK_COLORS.get(kind, BRAND_INT))}
    title = tidy(fill(template.get("title"), values, kinds, escape=False))[:LIMITS["title"]]
    if title:
        embed["title"] = title
    url = public_url(fill(template.get("url"), values, kinds, escape=False))
    if url and title:
        embed["url"] = url
    description = tidy(fill(template.get("description"), values, kinds, escape=True))[:LIMITS["description"]]
    if description:
        embed["description"] = description
    author = template.get("author") if isinstance(template.get("author"), dict) else {}
    author_name = tidy(fill(author.get("name"), values, kinds, escape=False))[:LIMITS["author"]]
    if author_name:
        embed["author"] = {"name": author_name}
        for key in ("url", "icon_url"):
            link = public_url(fill(author.get(key), values, kinds, escape=False))
            if link:
                embed["author"][key] = link
    fields = []
    for field in template.get("fields") or []:
        if not isinstance(field, dict):
            continue
        name = tidy(fill(field.get("name"), values, kinds, escape=False))[:LIMITS["field_name"]]
        value = tidy(fill(field.get("value"), values, kinds, escape=True))[:LIMITS["field_value"]]
        if name and value:
            fields.append({"name": name, "value": value, "inline": bool(field.get("inline", True))})
    fields = (fields + row_fields)[:LIMITS["fields"]]
    if fields:
        embed["fields"] = fields
    for key in ("thumbnail", "image"):
        raw = template.get(key)
        if key == "image" and key not in template and spec.get("image_by_default"):
            # Das große Bild ist ein eigenes Feld (#2743): Eine gespeicherte Gestaltung ohne „image“ (älter als das Bild)
            # zeigt es trotzdem wie der Standard - abschalten geht nur ausdrücklich mit „image“: false.
            raw = spec["default"].get("image")
        part = raw if isinstance(raw, dict) else {}
        link = public_url(fill(part.get("url"), values, kinds, escape=False))
        if link:
            embed[key] = {"url": link}
    footer = template.get("footer") if isinstance(template.get("footer"), dict) else {}
    footer_text = tidy(fill(footer.get("text"), values, kinds, escape=False))[:LIMITS["footer"]]
    if footer_text:
        embed["footer"] = {"text": footer_text}
        icon = public_url(fill(footer.get("icon_url"), values, kinds, escape=False))
        if icon:
            embed["footer"]["icon_url"] = icon
    if template.get("timestamp"):
        embed["timestamp"] = str(values.get("timestamp_iso") or current.isoformat())
    _fit_total(embed)
    content = tidy(fill(template.get("content"), values, kinds, escape=True))[:LIMITS["content"]]
    return {"content": content or None, "embed": embed}


def embed_length(embed: dict) -> int:
    """Was Discord auf die 6000 Zeichen anrechnet."""
    total = len(embed.get("title") or "") + len(embed.get("description") or "")
    total += len((embed.get("author") or {}).get("name") or "") + len((embed.get("footer") or {}).get("text") or "")
    total += sum(len(field.get("name") or "") + len(field.get("value") or "") for field in embed.get("fields") or [])
    return total


def _fit_total(embed: dict) -> None:
    """Über 6000 Zeichen: erst Felder vom Ende, dann den Text kürzen - lieber knapp als gar nicht gesendet."""
    while embed_length(embed) > LIMITS["total"] and embed.get("fields"):
        embed["fields"].pop()
        if not embed["fields"]:
            embed.pop("fields")
    overflow = embed_length(embed) - LIMITS["total"]
    if overflow > 0 and embed.get("description"):
        embed["description"] = embed["description"][: max(0, len(embed["description"]) - overflow - 1)] + "…"


# ---------------------------------------------------------------- Prüfen

def _texts(template: dict) -> list[tuple[str, str]]:
    """Alle Textstellen einer Vorlage als (Stelle, Text)."""
    out = []
    for key in ("content", "title", "url", "description", "row", "empty", "color"):
        if isinstance(template.get(key), str):
            out.append((key, template[key]))
    for part, keys in (("author", ("name", "url", "icon_url")), ("thumbnail", ("url",)), ("image", ("url",)),
                       ("footer", ("text", "icon_url")), ("row_field", ("name", "value"))):
        value = template.get(part)
        if isinstance(value, dict):
            for key in keys:
                if isinstance(value.get(key), str):
                    out.append((f"{part}.{key}", value[key]))
    for index, field in enumerate(template.get("fields") or []):
        if isinstance(field, dict):
            for key in ("name", "value"):
                if isinstance(field.get(key), str):
                    out.append((f"fields.{index}.{key}", field[key]))
    return out


def _slot_label(slot: str) -> str:
    if slot.startswith("fields."):
        _, index, key = slot.split(".")
        return f"Feld {int(index) + 1} ({'Name' if key == 'name' else 'Inhalt'})"
    return SLOT_LABELS.get(slot, slot)


def validate(kind: str, template, *, origin: str = "https://example.org") -> list[str]:
    """Fehler in Worten - leer heißt: so lässt sich speichern und senden."""
    if kind not in KINDS:
        return ["Diese Meldungsart gibt es nicht."]
    if not isinstance(template, dict):
        return ["Die Vorlage muss ein JSON-Objekt sein – in geschweiften Klammern."]
    errors = []
    unknown = [key for key in template if key not in TEMPLATE_KEYS]
    if unknown:
        errors.append(f"Unbekannter Eintrag: {', '.join(unknown)} – möglich sind {', '.join(TEMPLATE_KEYS)}.")
    spec = KINDS[kind]
    allowed = set(placeholders(kind))
    row_only = placeholder_rows(kind)
    for slot, text in _texts(template):
        names = PLACEHOLDER_RE.findall(text)
        bad = [name for name in names if name not in allowed]
        if bad:
            errors.append(f"Unbekannter Platzhalter {', '.join('{' + name + '}' for name in bad)} in „{_slot_label(slot)}“.")
        in_row = slot == "row" or slot.startswith("row_field.")
        misplaced = [name for name in names if name in row_only and not in_row]
        if misplaced:
            errors.append(f"{', '.join('{' + name + '}' for name in misplaced)} gibt es nur je Eintrag (Zeile oder Feld je Eintrag), nicht in „{_slot_label(slot)}“.")
        for name in discord_emojis.names_in(text):
            if not discord_emojis.valid_name(name):
                errors.append(f"„{{emoji:{name}}}“ in „{_slot_label(slot)}“: ein Emoji-Name hat 2 bis 32 Zeichen, nur Buchstaben, Ziffern und _.")
        if slot in discord_emojis.PLAIN_SLOTS and (discord_emojis.names_in(text) or "{rang_emoji}" in text or "{spiel_emoji}" in text or "{status_emoji}" in text):
            errors.append(f"In „{_slot_label(slot)}“ zeigt Discord keine Server-Emojis – nimm Titel, Text oder ein Feld.")
        for problem in wording_problems(discord_emojis.TOKEN_RE.sub("", PLACEHOLDER_RE.sub("", text))):
            errors.append(f"{problem} („{_slot_label(slot)}“)")
        if MASS_MENTION_RE.search(text):
            errors.append(f"@everyone und @here gehen nicht („{_slot_label(slot)}“) – für eine Erwähnung die Rolle wählen und {{role}} verwenden.")
        if slot in URL_SLOTS and text.strip() and not text.strip().startswith("{") and not public_url(text.strip().replace("{site}", origin)):
            errors.append(f"„{_slot_label(slot)}“ braucht eine volle Adresse mit https:// oder einen Platzhalter.")
    if any(slot != "content" and "{role}" in text for slot, text in _texts(template)):
        errors.append("{role} pingt nur im Text über dem Kasten – im Kasten selbst erwähnt Discord niemanden.")
    color = template.get("color")
    if color is not None and not (isinstance(color, int) and 0 <= color <= 0xFFFFFF) and not COLOR_RE.match(str(color).strip()) \
            and not re.fullmatch(r"\{[a-z_]+\}", str(color).strip()):
        errors.append("Die Farbe ist ein Farbcode wie #9146FF.")
    if template.get("fields") is not None and not isinstance(template.get("fields"), list):
        errors.append("„fields“ ist eine Liste von Feldern.")
    elif len(template.get("fields") or []) > LIMITS["fields"]:
        errors.append(f"Höchstens {LIMITS['fields']} Felder.")
    if spec.get("list"):
        if template.get("rows") not in (None, "lines", "fields"):
            errors.append("„rows“ ist „lines“ (Zeilen im Text) oder „fields“ (ein Feld je Eintrag).")
        try:
            max_rows = int(template.get("max_rows") or spec.get("max_rows") or 10)
        except (TypeError, ValueError):
            max_rows = 0
        if not 1 <= max_rows <= LIMITS["fields"]:
            errors.append(f"„max_rows“ liegt zwischen 1 und {LIMITS['fields']}.")
    elif any(key in template for key in ("rows", "row", "row_field", "empty", "max_rows")):
        errors.append("Zeilen je Eintrag gibt es nur bei Listen (Antwort auf /wer-streamt, Nächste Events, Rangliste).")
    for key, limit in (("content", LIMITS["content"]), ("title", LIMITS["title"]), ("description", LIMITS["description"])):
        if isinstance(template.get(key), str) and len(template[key]) > limit:
            errors.append(f"„{SLOT_LABELS[key]}“ ist zu lang – höchstens {limit} Zeichen.")
    if errors:
        return errors
    values, rows = sample(kind, origin)
    rendered = render(kind, template, values, rows)
    embed = rendered["embed"]
    if not any(embed.get(key) for key in ("title", "description", "fields", "image", "author")):
        errors.append("Die Meldung wäre leer – Titel, Text, ein Feld oder ein Bild braucht es.")
    if embed_length(embed) > LIMITS["total"]:
        errors.append(f"Zu viel Text – Discord nimmt höchstens {LIMITS['total']} Zeichen je Kasten.")
    return errors


def sample(kind: str, origin: str) -> tuple[dict, list[dict]]:
    """Beispielwerte für Vorschau und Prüfung."""
    values = {name: entry[2].replace("{origin}", origin) for name, entry in {**COMMON, **KINDS[kind].get("placeholders", {})}.items()}
    rows: list[dict] = []
    if KINDS[kind].get("list"):
        row = {name: entry[2].replace("{origin}", origin) for name, entry in KINDS[kind].get("row_placeholders", {}).items()}
        rows = [row]
        if kind == "ranking":
            rows = [{**row, "medal": medal, "rank": str(rank), "name": name, "points": points}
                    for rank, (medal, name, points) in enumerate([("🥇", "Paula", "120,5"), ("🥈", "Leon", "80"), ("🥉", "Mira", "64")], start=1)]
        elif kind == "rank_up":
            rows = [row, {**row, "name": "Leon", "rang_name": "Jäger", "rang_emoji": "{emoji:rang_04_jaeger}", "level": "15"}]
        elif kind == "events":
            rows = [row, {**row, "icon": "📅", "date": "Sa, 10.10.2026 · 19:00 Uhr", "name": "LAN-Party", "link": f"{origin}/events/lan-party", "kind": "Event", "state": "Plätze frei"}]
    if kind == "stream_live":
        values["role"] = "@Stream-Ping"
    # Fester Zeitpunkt passend zu „19:15 Uhr“ - die Vorschau mit Beispielwerten sieht jedes Mal gleich aus.
    values["timestamp_iso"] = "2026-10-03T17:15:00+00:00"
    return values, rows


# ---------------------------------------------------------------- Speichern

def default_template(kind: str) -> dict:
    return copy.deepcopy(KINDS[kind]["default"])


async def stored_templates(db) -> dict:
    doc = await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}) or {}
    templates = doc.get("templates")
    return templates if isinstance(templates, dict) else {}


async def template_for(db, kind: str) -> dict:
    """Die eigene Fassung, sonst der Standard."""
    custom = (await stored_templates(db)).get(kind)
    return copy.deepcopy(custom) if isinstance(custom, dict) else default_template(kind)


async def save_template(db, kind: str, template: dict, actor_id: str | None) -> None:
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {f"templates.{kind}": template, f"changed.{kind}": {"at": now_utc().isoformat(), "by": actor_id}},
                                                       "$setOnInsert": {"id": SETTINGS_ID}}, upsert=True)


async def reset_template(db, kind: str) -> None:
    await db.settings.update_one({"id": SETTINGS_ID}, {"$unset": {f"templates.{kind}": "", f"changed.{kind}": ""}})


def vienna_time(value) -> str:
    """„19:15 Uhr“ aus einem ISO-Zeitpunkt."""
    parsed = as_utc(value)  # ohne Zone die Wiener Uhr (#1568), nie die Uhr des Servers
    return parsed.astimezone(VIENNA).strftime("%H:%M Uhr") if parsed else ""


async def designed(db, kind: str, values: dict, *, now: datetime | None = None) -> dict:
    """Eine Meldung im Aussehen der Gestaltung (#866 Teil 2): eigene Fassung oder Standard, mit den gemeinsamen Werten."""
    return render(kind, await template_for(db, kind), {**await common_values(db, now), **values}, now=now)


async def common_values(db, now: datetime | None = None) -> dict:
    """Was jede Vorlage kennt: Adresse, Vereinsname, Logo, „jetzt“."""
    from services.platform_links import frontend_url

    origin = (frontend_url() or "https://lionsquad.at").rstrip("/")
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "club_name": 1}) or {}
    current = (now or now_utc()).astimezone(VIENNA)
    return {"site": origin, "club": branding.get("club_name") or CLUB_NAME, "logo": f"{origin}/assets/brand/tls-favicon.png",
            "now": format_moment(current, now=current)}
