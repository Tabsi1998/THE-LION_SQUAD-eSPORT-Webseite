"""Erfolge II, Katalog D (#615): Verein, Besonders, Geheim - 42 Gruppen als Daten der Stufenleiter v2.

Verein (nur Mitglieder, mit dem XP-Bonus aus E7), Besonders (Legendär, je eine Stufe), Geheim (versteckt bis zur
Freischaltung, 40 Punkte, mit Tipp beim Siegel). Seit #2741 dazu die Nachteule (geheim) und der Jahressieger (legendär). Die sieben Negativ-Gruppen bleiben unverändert im alten Block. Papierkram (Öffnen-Spur in
``document_opens``), Vorstandsarbeit (Datum je Funktion aus Dolibarr bzw. je Zuweisung von Hand) und Sprinter
(``profile_completed_at``) sind seit dem Nachtrag messbar; Eierkönig kam mit der Ostereiersuche (#646) dazu.
Versammlungsbesucher, Mitgliederstimme, Helfer und Helferstunden zählen, seit die Website mitschreibt, was sie aus der
Vereinsakte ohnehin liest (``services/member_activity.py``: Einlass, Abstimmungen, Teilnahmen - nur Zahlen, nie eine
Antwort). Vier Gruppen aus #615 fehlen weiter, weil es ihre Daten nicht gibt: LAN-Crew (ein Helferdienst trägt keine
Art, nur den Namen der Veranstaltung), Pünktlicher Beitrag (Rechnungen nennen Status und Fälligkeit, kein Zahldatum),
Förderer (Spenden kommen über die Schnittstelle nicht) und Mitglieder werben (Einladungslinks gibt es nicht).
"""
from __future__ import annotations

from .catalog_a import _group

REPLACED: dict[str, str] = {}
# Gleicher Code wie im alten Katalog, neue Leiter beziehungsweise neue Form (Hand-Gruppen behalten ihre Höhe).
REDEFINED = ("membership_tenure", "ehrenloewe", "gamers_heaven", "lan_founder", "beta_tester", "streamer_verified", "sponsor_friend")


def _d(*args, **kwargs):
    return _group(*args, catalog="D", **kwargs)


def _special(code, name, description, how_to, icon, art, key, *, sort_order, target=1, manual=False, step="Erreicht.", retired=None,
             role_only=False):
    """Besonders: eine legendäre Stufe - von Hand oder mit einem Zähler und Ziel. ``retired``: der Grund, warum sie nicht
    mehr erreichbar ist; ``role_only``: nur mit einer Aufgabe im Verein (#2339)."""
    return _d(code, name, "special", description, how_to, icon, art, None if manual else key, [target], step, sort_order=sort_order,
              materials=["legendary"], manual=manual, retired=retired, role_only=role_only)


def _hidden(code, name, description, how_to, icon, art, key, *, sort_order, hint, target=1, step="Gefunden."):
    """Geheim: eine versteckte Stufe, erst nach der Freischaltung mit Namen zu sehen. ``hint`` (#2741): der Tipp beim
    Siegel für alle, die ihn noch nicht gefunden haben - er verrät weder Namen noch Bedingung. Die Verwaltung kann ihn
    ändern; der Seed setzt ihn nur, solange sie es nicht getan hat (``hint_manual``)."""
    return _d(code, name, "hidden", description, how_to, icon, art, key, [target], step, sort_order=sort_order, materials=["hidden"],
              hint=hint)


CLUB = [
    _d("membership_tenure", "Vereinsmitglied", "club", "Bleib dem Verein treu.", "Tage als aktives Mitglied - die Zeit läuft von selbst.",
       "crown", "membership-card", "membership_days", [1, 180, 365, 730, 1095, 1825, 3650], "{n} Mitglied.", sort_order=910, unit=" Tage"),
    # Gezählt wird, wenn die eigene Karte geöffnet wird (services/achievement_triggers.py) - und beim Hinzufügen zu Google Wallet (#2692).
    _d("member_card", "Mitgliedskarte", "club", "Hol dir deine Mitgliedskarte aufs Handy.", "Öffne deine Mitgliedskarte in der LionsAPP unter „Verein → Karte“ oder auf der Website unter „Meine Mitgliedschaft“ – einmal reicht. Wurde deine Karte beim Einlass einer Generalversammlung gescannt, zählt das auch.",
       "id-card", "member-card", "member_card_added", [1], "Mitgliedskarte geöffnet.", sort_order=911),
    _d("club_events", "Vereinsleben", "club", "Sei bei vereinsinternen Events dabei.", "Zu vereinsinternen Events anmelden und vor Ort einchecken lassen - Events nur für Mitglieder, Vereinsabende und interne Veranstaltungen. Jedes zählt einmal, abgesagte nicht.",
       "users", "club-house", "club_events_attended", [1, 5, 15, 30, 60], "{n} interne Events besucht.", sort_order=912),
    _d("volunteer", "Ehrenamt", "club", "Pack im Verein mit an.", "Von Hand vergeben: Der Vorstand entscheidet, die Redaktion trägt ein - wenn du dich ehrenamtlich im Verein einbringst. Jeder Einsatz zählt einmal.",
       "heart-handshake", "volunteer", None, [1, 3, 7, 15, 30], "{n}-mal ehrenamtlich dabei.", sort_order=913, manual=True),
    _d("documents_read", "Papierkram", "club", "Lies, was der Verein beschließt.", "Dokumente im Mitgliederbereich öffnen - jedes zählt einmal.",
       "file-text", "clipboard", "member_documents_opened", [1, 5, 15], "{n} Vereinsdokumente gelesen.", sort_order=915),
    # Ein Vorstandsamt vergibt die Generalversammlung (#2339): sichtbar für alle, zählt aber nicht für Kategorie-Meister.
    _d("board_service", "Vorstandsarbeit", "club", "Übernimm Verantwortung im Vorstand.", "Tage in einem Vorstandsamt - die Zeit läuft von selbst, solange du im Amt bist. Zählt nicht für Kategorie-Meister und Hundert Prozent, weil das Amt gewählt wird.",
       "landmark", "gavel", "board_days", [90, 365, 730, 1095, 1825], "{n} im Vorstand.", sort_order=916, unit=" Tage", role_only=True),
    # Jubiläen (#848): runde Jahre ab dem Mitgliedsbeginn aus der Mitgliederverwaltung - mit eigenem Abzeichen.
    _d("membership_jubilee", "Vereinsjubiläum", "club", "Feiere runde Jahre im Verein.", "Volle Jahre seit deinem Mitgliedsbeginn - 5, 10 und 25 Jahre sind ein Jubiläum.",
       "award", "jubilee", "membership_years", [5, 10, 25], "{n} im Verein.", sort_order=917, unit=" Jahre"),
    # Rest aus #615: was die Mitgliederverwaltung je Mitglied führt - jede Gruppe mit eigenem Motiv
    # (frontend/src/components/achievements/motifs/club.jsx).
    _d("meetings", "Versammlungsbesucher", "club", "Komm zur Generalversammlung.", "Bei der Generalversammlung am Eingang die Mitgliedskarte scannen lassen oder dort abstimmen - jede Versammlung zählt einmal.",
       "users-round", "assembly", "meetings_attended", [1, 3, 5, 10, 20], "{n}-mal bei der Generalversammlung dabei.", sort_order=918),
    _d("member_votes", "Mitgliederstimme", "club", "Bestimm mit, wohin der Verein geht.", "Bei den Abstimmungen der Generalversammlung deine Stimme abgeben - jede Abstimmung zählt einmal. Gezählt wird nur, dass du abgestimmt hast, nie wie.",
       "check-check", "ballot-box", "member_votes_cast", [1, 5, 15, 40, 100], "{n}-mal abgestimmt.", sort_order=919),
    _d("helper_shifts", "Helfer", "club", "Pack bei Veranstaltungen des Vereins mit an.", "Im Mitgliederbereich unter „Helfen“ einen Dienst anfragen - er zählt, sobald der Vorstand ihn bestätigt hat und der Tag vorbei ist.",
       "hand-helping", "helper-vest", "helper_shifts_completed", [1, 3, 7, 15, 30, 60, 100], "{n}-mal Helferdienst geleistet.", sort_order=920),
    _d("helper_hours", "Helferstunden", "club", "Sammle Stunden im Einsatz für den Verein.", "Die Stunden deiner bestätigten Helferdienste zählen zusammen - vom Vorstand notiert oder die Länge der Schicht.",
       "timer", "helper-hours", "helper_hours", [5, 20, 50, 100, 250], "{n} Helferstunden geleistet.", sort_order=921),
]

SPECIAL = [
    # Gründungsmitglied (#2741, Fabian 01.12./02.12.2026): legendär, in „Besonders“ und für alle sichtbar - nicht mehr
    # erreichbar, die vorhandenen Vergaben bleiben (Code und Stufe wie bisher).
    _special("founding_member", "Gründungsmitglied", "Von Anfang an dabei.", "Mitglied seit dem Gründungsjahr des Vereins - das lässt sich nicht nachholen.", "flag", "founding-flag", "member_since_founding_year", sort_order=1009, step="Seit dem Gründungsjahr dabei.",
             retired="Nur für Mitglieder seit dem Gründungsjahr – das lässt sich nicht mehr erreichen."),
    _special("ehrenloewe", "Ehrenlöwe", "Die höchste Ehrung des Vereins.", "Von Hand vergeben: Der Vorstand entscheidet, die Redaktion trägt ein - für besondere Verdienste um den Verein.", "crown", "honor-lion", None, sort_order=1010, manual=True, step="Ehrenlöwe des Vereins."),
    _special("gamers_heaven", "Gamers Heaven", "Live beim Gamers Heaven dabei gewesen.", "Von Hand vergeben: Nach dem Event trägt die Redaktion ihn bei allen ein, die beim Gamers Heaven dabei waren.", "rocket", "gamers-heaven", None, sort_order=1011, manual=True, step="Beim Gamers Heaven dabei."),
    _special("lan_founder", "LAN-Gründer", "Bei der ersten LAN mit dabei.", "Von Hand vergeben: Die Redaktion trägt ihn bei allen ein, die bei der ersten LAN des Vereins dabei waren.", "server", "lan-founder", None, sort_order=1012, manual=True, step="Bei der ersten LAN dabei.",
             retired="Die erste LAN des Vereins ist vorbei – wer dabei war, hat ihn."),
    _special("beta_tester", "Beta-Tester", "Die Plattform vor dem Start getestet.", "Von Hand vergeben: Die Redaktion trägt ihn bei allen ein, die die Plattform vor dem Start getestet haben.", "flask-conical", "beta", None, sort_order=1013, manual=True, step="Plattform vor dem Start getestet.",
             retired="Die Testphase vor dem Start der Plattform ist vorbei."),
    # Seit #2338 automatisch (Zähler streamer_verified) - und weiter von Hand vergebbar; Handvergaben bleiben.
    _special("streamer_verified", "Verifizierter Streamer", "Vom Verein bestätigter Kanal.", "Dein Twitch-Konto ist per Anmeldung verknüpft und der Verein führt dich als Streamer oder Creator. Zählt nicht für Kategorie-Meister und Hundert Prozent, weil der Verein entscheidet.", "badge-check", "verified-stream", "streamer_verified", sort_order=1014, step="Kanal bestätigt.",
             role_only=True),
    _special("sponsor_friend", "Sponsorenfreund", "Hat dem Verein einen Sponsor gebracht.", "Von Hand vergeben: Der Vorstand entscheidet, die Redaktion trägt ein - wenn du dem Verein einen Sponsor vermittelt hast.", "handshake", "sponsor", None, sort_order=1015, manual=True, step="Sponsor vermittelt."),
    _special("hall_of_fame", "Hall of Fame", "Ein Name, der bleibt.", "Von Hand vergeben: Der Vorstand entscheidet, die Redaktion trägt ein - für Menschen, die den Verein nachhaltig geprägt haben.", "landmark", "hall-of-fame", None, sort_order=1016, manual=True, step="In der Hall of Fame."),
    _special("season_mvp", "Saison-MVP", "Die Spielerin oder der Spieler der Saison.", "Von Hand vergeben: Der Vorstand entscheidet, die Redaktion trägt ein - je Saison für die Spielerin oder den Spieler der Saison.", "star", "mvp", None, sort_order=1017, manual=True, step="MVP einer Saison."),
    _special("pioneer", "Pionier", "Eines der ersten hundert Konten.", "Nur die ersten hundert Konten der Plattform - lässt sich nicht nachholen.", "compass", "pioneer", "pioneer_account", sort_order=1018, step="Unter den ersten hundert."),
    _special("grand_slam", "Grand Slam", "Drei Spiele in einer Saison gewonnen.", "Turniere in drei verschiedenen Spielen in ein und derselben Saison gewinnen.", "trophy", "grand-slam", "distinct_game_wins_one_season", sort_order=1019, target=3, step="Drei Spiele in einer Saison gewonnen."),
    # Eiserner Löwe (#2339): nicht mehr dasselbe wie Treue VII (365 Tage in Folge angemeldet) - ein Jahr lang Monat für
    # Monat gespielt. Wer ihn über die Anmeldeserie schon hat, behält ihn.
    _special("iron_lion", "Eiserner Löwe", "Ein Jahr lang Monat für Monat im Wettkampf.", "Zwölf Kalendermonate in Folge (Wien) in jedem Monat mindestens ein Match spielen - in Turnieren oder der Vereinsliga. Freilose und nicht angetretene Spiele zählen nicht, kampflose Siege schon. Die längste Folge zählt.", "shield", "iron-lion", "match_months_streak_max", sort_order=1020, target=12, step="Zwölf Monate in Folge gespielt."),
    # Hundert Prozent (#2339): dieselbe Rechnung wie Kategorie-Meister, über alle Kategorien (services/achievement_reach.py).
    _special("completionist", "Hundert Prozent", "Alle erreichbaren Erfolge freigeschaltet.", "Jede erreichbare Stufe in allen Kategorien ist erreicht - gezählt wie bei Kategorie-Meister: ohne geheime, negative und von Hand vergebene Stufen, ohne die der Leitung oder einer Aufgabe im Verein und ohne nicht mehr erreichbare. Den Verein brauchen nur Mitglieder.", "check-circle-2", "hundred", "all_visible_achievements", sort_order=1021, step="Alle erreichbaren Erfolge freigeschaltet."),
    _special("new_year", "Silvester dabei", "Um Mitternacht zu Silvester online gewesen.", "Am 31.12. um Mitternacht auf der Seite oder in der App sein.", "party-popper", "fireworks", "online_at_new_year", sort_order=1022, step="Silvester um Mitternacht dabei."),
    _special("advent_all", "Alle Türchen", "Alle 24 Türchen des Adventkalenders geöffnet.", "Jeden Tag im Advent das Türchen öffnen.", "calendar-heart", "advent", "advent_doors_opened", sort_order=1023, target=24, step="Alle 24 Türchen geöffnet."),
    _special("halloween", "Gruselnacht", "Am 31. Oktober abends den Kürbis angeklickt.", "Am 31.10. ab 18 Uhr den Kürbis oder die Laterne anklicken.", "ghost", "pumpkin-night", "halloween_pumpkin", sort_order=1024, step="Gruselnacht erlebt."),
    # Eierkönig (#615, #646): kam erst mit der Eiersuche dazu.
    _special("egg_king", "Eierkönig", "Bei der Ostereiersuche alle Eier gefunden.", "Zu Ostern alle versteckten Eier auf der Website und in der App finden.", "egg", "egg-king", "easter_hunts_completed", sort_order=1025, step="Alle Eier gefunden."),
    # Jahressieger (#2741): Platz 1 der Jahreswertung - die „Saison“ der Erfolge ist die Jahreswertung (season_routes, Abschluss
    # schreibt season_standings). Derselbe Zähler wie Saisonmeister I, als eigene legendäre Ehrung.
    _special("year_champion", "Jahressieger", "Die Jahreswertung gewonnen.", "Platz 1 in der Rangliste einer abgeschlossenen Jahreswertung - jede gewonnene Jahreswertung zählt, auch eine frühere.", "trophy", "champion", "season_wins", sort_order=1026, step="Jahreswertung gewonnen."),
]

# Die Tipps (#2741) hat Fabian am 01.12.2026 freigegeben (Eulenstunde am 02.12.2026). Texte an die Zähler
# angepasst: Nachtschicht zählt von 22 bis 6 Uhr, Erstes Ei jedes Ei, Schneekönig über alle Winter zusammen.
HIDDEN = [
    _hidden("konami", "Konami", "Die alte Tastenfolge.", "Hoch, hoch, runter, runter, links, rechts, links, rechts, B, A - auf der Website.", "gamepad-2", "arrow-keys", "konami_found", sort_order=1110,
            hint="Kennst du noch die alten Cheatcodes? Probier sie ruhig aus."),
    _hidden("lost", "Verlaufen", "Auf der 404-Seite den Löwen gefunden.", "Auf einer Seite, die es nicht gibt, den Löwen anklicken.", "map-pin-off", "lost", "lost_404", sort_order=1111,
            hint="Verirr dich ruhig einmal – vielleicht wartet dort jemand auf dich."),
    _hidden("witching_hour", "Geisterstunde", "Ein Match zwischen Mitternacht und Viertel nach beendet.", "Zwischen 00:00 und 00:15 ein Match abschließen.", "moon-star", "witching-hour", "witching_hour_matches", sort_order=1112,
            hint="Spiel ruhig spät – wenn die Uhr zwölf schlägt, wird's spannend."),
    _hidden("lucky_seven", "Glückliche Sieben", "Sieben Siege an einem Siebten.", "An einem 7. des Monats sieben Matches gewinnen.", "clover", "seven", "lucky_seven_days", sort_order=1113,
            hint="An manchen Tagen im Monat hast du besonders viel Glück."),
    _hidden("palindrome", "Spiegelbild", "Eine Rundenzeit, die sich von hinten liest wie von vorn.", "Zum Beispiel 1:23.321 auf einer Fast-Lap-Strecke.", "flip-horizontal", "palindrome", "palindrome_laps", sort_order=1114,
            hint="Schau dir deine Rundenzeiten auch einmal von hinten an."),
    _hidden("echo", "Echo", "Dreimal hintereinander dasselbe Ergebnis.", "Drei Matches in Folge mit demselben Stand beenden.", "repeat", "echo", "echo_results", sort_order=1115,
            hint="Hast du schon mal ein Ergebnis gehört, das nachhallt?"),
    _hidden("night_shift", "Nachtschicht", "Fünf Matches in einer Nacht.", "Zwischen 22 und 6 Uhr (Wien) fünf Matches in derselben Nacht abschließen.", "moon", "night-shift", "night_shift_nights", sort_order=1116,
            hint="Wenn alle schlafen, fängt deine Schicht erst richtig an."),
    _hidden("explorer", "Entdecker", "Jede öffentliche Seite einmal besucht.", "Alle Bereiche der Website einmal öffnen.", "compass", "explorer", "explorer_done", sort_order=1117,
            hint="Schau dich ruhig überall auf der Seite um."),
    _hidden("lion_tamer", "Löwenbändiger", "Das Logo zwanzigmal angeklickt.", "Das Logo oben links - zwanzigmal.", "hand", "lion-tamer", "logo_clicks", sort_order=1118, target=20,
            hint="Unser Löwe mag Aufmerksamkeit – wie viel, findest du selbst heraus."),
    _hidden("full_moon", "Vollmond", "Bei Vollmond ein Match gewonnen.", "Ein Match gewinnen, während der Mond voll ist (die Phase wird berechnet).", "circle", "full-moon", "full_moon_wins", sort_order=1119,
            hint="Schau vor dem Match öfter mal zum Himmel hinauf."),
    _hidden("leap_day", "Zeitreisender", "Am 29. Februar angemeldet gewesen.", "An einem Schalttag vorbeischauen.", "calendar-clock", "leap-day", "leap_day_logins", sort_order=1120,
            hint="Manche Tage stehen nicht in jedem Kalender – sei dann da."),
    _hidden("snow_king", "Schneekönig", "Fünfzig Schneeflocken gefangen.", "Im Winter Schneeflocken anklicken - fünfzig insgesamt, über alle Winter zusammengezählt.", "snowflake", "snow-king", "snowflakes_clicked", sort_order=1121, target=50,
            hint="Augen auf, wenn es auf der Seite schneit."),
    _hidden("first_egg", "Erstes Ei", "Das erste Osterei gefunden.", "Zu Ostern ein Ei entdecken - das erste zählt, egal in welchem Jahr.", "egg", "first-egg", "easter_eggs_found", sort_order=1122,
            hint="Im Frühling versteckt sich etwas Buntes – halt die Augen offen."),
    # Sprinter: geht nur in den ersten zehn Minuten nach der Registrierung - der Tipp sagt das ehrlich, statt bestehende
    # Konten loszuschicken.
    _hidden("sprinter", "Sprinter", "Das Profil in Rekordzeit vollständig.", "Binnen zehn Minuten nach der Registrierung das Profil ganz ausfüllen.", "zap", "lightning", "profile_completed_fast", sort_order=1123,
            hint="Den gibt es nur ganz am Anfang – wer neu dabei ist, sollte keine Zeit verlieren."),
    # Eulenstunde (#2741, neu, Fabian 02.12.2026): ein Match, das zwischen 2:00 und 3:59 Uhr (Wien) endet - anders als die
    # Nachtschicht (fünf in einer Nacht) und die Geisterstunde (Mitternacht). „Nachteule“ bleibt die öffentliche Gruppe.
    _hidden("night_owl", "Eulenstunde", "Ein Match mitten in der Nacht beendet.", "Zwischen 2 und 4 Uhr (Wien) ein Match abschließen.", "moon-star", "owl", "night_owl_matches", sort_order=1124,
            hint="Manche Erfolge gibt es nur, wenn andere schlafen."),
]

for _club_group, _club_tiers in CLUB:
    _club_group["member_only"] = True
    for _tier in _club_tiers:
        _tier["member_only"] = True

# Besonders ist für alle (#2741): ausdrücklich nicht nur für Mitglieder - der Seed überschreibt so auch einen älteren Stand,
# in dem das Gründungsmitglied noch im Verein stand.
for _special_group, _special_tiers in SPECIAL:
    _special_group["member_only"] = False

# Szenen (#2741): eine neutrale Kennung je geheimer und legendärer Gruppe. Das Web lädt Szene bzw. Wappen über sie - sie
# verrät weder Code noch Namen und steht nur dort, wo die Gruppe ohnehin zu sehen ist (bei Geheimen: gefunden, Verwaltung).
# Gegenstück: frontend/src/components/achievements/scenes/sets/<scene_id>.jsx (Wächter: tests/test_achievement_scenes_flow.py).
SCENE_IDS: dict[str, str] = {
    "konami": "sf48362", "lost": "sc72b23", "witching_hour": "sac0ee0", "lucky_seven": "seae32a", "palindrome": "s818bb0",
    "echo": "s5f75ed", "night_shift": "sf91b2c", "explorer": "s2b528e", "lion_tamer": "s23f97d", "full_moon": "s3cc914",
    "leap_day": "saa35c7", "snow_king": "sfaa43d", "first_egg": "s16ae74", "sprinter": "sff06c7", "night_owl": "s0bfc73",
    "ehrenloewe": "sbee44c", "hall_of_fame": "sb838f2", "iron_lion": "s6a5da5", "sponsor_friend": "sb7ead3",
    "streamer_verified": "s97d705", "founding_member": "s88d6c0", "pioneer": "s74f6c6", "beta_tester": "s70db40",
    "lan_founder": "s78f371", "season_mvp": "sc2c05b", "grand_slam": "s5b42db", "completionist": "s458e22",
    "gamers_heaven": "s66a861", "new_year": "s0c9525", "advent_all": "s362b1b", "halloween": "se8679a", "egg_king": "sf1bc03",
    "year_champion": "sf0d9a5",
}
for _scene_group, _scene_tiers in SPECIAL + HIDDEN:
    _scene_group["scene_id"] = SCENE_IDS[_scene_group["code"]]

GROUPS_D: list[dict] = [group for group, _tiers in CLUB + SPECIAL + HIDDEN]
TIERS_D: list[dict] = [t for _group, tiers in CLUB + SPECIAL + HIDDEN for t in tiers]
