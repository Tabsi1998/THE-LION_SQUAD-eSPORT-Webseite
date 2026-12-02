"""Weibliche Formen der Erfolgsnamen („Schneekönig“ → „Schneekönigin“): je Gruppe ``name_f``, die Stufen bekommen ihn mit
ihrer Nummer („Schneekönigin I“). Welche Form eine Person sieht, entscheidet ``services/achievement_names.py`` -
ohne Person (der allgemeine Katalog) bleibt der heutige Name.

Eingetragen ist nur, wo es sprachlich passt: Personen-Bezeichnungen (Sammler, Besucher, Nutzer, König …). Sachnamen
(„Siegesserie“, „Podest“), geschlechtsneutrale Wörter („Mitglied“, „Stammgast“, „Champion“) und englische Namen bleiben
ohne. Die Prüfung (``validate.py``) verlangt: wenn ``name_f``, dann an jeder Stufe der Gruppe und nie gleich dem Namen.
"""
from __future__ import annotations

GROUP_NAMES_F: dict[str, str] = {
    # Spielen
    "matches_played": "Spielmacherin",
    "matches_won": "Siegerin",
    "maps_played": "Kartenkennerin",
    "early_bird_match": "Frühaufsteherin",
    "weekend_warrior": "Wochenend-Kriegerin",
    "result_reporter": "Ergebnis-Melderin",
    "giant_slayer": "Riesentöterin",
    "gg_giver": "Gute Verliererin",
    # Turnier
    "tournaments_registered": "Turnierveteranin",
    "tournaments_completed": "Durchzieherin",
    "finals": "Finalistin",
    "checkin_first": "Erste im Haus",
    "group_winner": "Gruppensiegerin",
    "referee": "Schiedsrichterin",
    "tournament_chat": "Turnier-Plauderin",
    "prize_winner": "Preisträgerin",
    # Fast Lap
    "laps_valid": "Rundenzählerin",
    "tracks": "Streckenkennerin",
    "grand_prix": "Grand-Prix-Fahrerin",
    # Saison
    "season_champion": "Saisonmeisterin",
    "season_climber": "Aufsteigerin",
    # Team
    "team_founder": "Gründerin",
    "team_wins": "Teamsiegerin",
    "team_captain": "Kapitänin",
    "team_recruiter": "Rekrutiererin",
    # Community
    "events_attended": "Eventgängerin",
    "events_hosted": "Gastgeberin",
    "friends": "Netzwerkerin",
    "community_chat": "Plauderin",
    "direct_messages": "Briefeschreiberin",
    "newsletter": "Abonnentin",
    "gallery_uploads": "Fotografin",
    "watchdog": "Aufpasserin",
    "sticker_collector": "Sticker-Sammlerin",
    "app_user": "App-Nutzerin",
    "mentor": "Mentorin",
    "bat_whisperer": "Fledermausflüsterin",
    "snow_catcher": "Flockenfängerin",
    "season_collector": "Jahreszeiten-Sammlerin",
    # Streaming & Creator
    "twitch_sessions": "Streamerin",
    "clips": "Clip-Macherin",
    "viewer": "Zuschauerin",
    # Profil & Konto
    "passkey": "Schlüsselmeisterin",
    "achievements_unlocked": "Sammlerin",
    "categories_complete": "Kategorie-Meisterin",
    "hidden_found": "Geheimnisträgerin",
    # Verein
    "meetings": "Versammlungsbesucherin",
    "helper_shifts": "Helferin",
    # Besonders
    "ehrenloewe": "Ehrenlöwin",
    "lan_founder": "LAN-Gründerin",
    "beta_tester": "Beta-Testerin",
    "streamer_verified": "Verifizierte Streamerin",
    "sponsor_friend": "Sponsorenfreundin",
    "pioneer": "Pionierin",
    "iron_lion": "Eiserne Löwin",
    "egg_king": "Eierkönigin",
    "year_champion": "Jahressiegerin",
    # Geheim
    "explorer": "Entdeckerin",
    "lion_tamer": "Löwenbändigerin",
    "leap_day": "Zeitreisende",
    "snow_king": "Schneekönigin",
    "sprinter": "Sprinterin",
    # Katalog G (#2691). Ohne weibliche Form bleiben die Sachnamen und neutralen Wörter: Abgeholt, App-Serie, Push-Profi,
    # Geehrt, Kalender-Stammgast, Rückblick.
    "feedback": "Rückmelderin",
    "first_in_hall": "Erste im Saal",
}

# Stufen mit eigenem Namen (die Negativ-Gruppen nennen jede Stufe einzeln).
TIER_NAMES_F: dict[str, str] = {
    "neg_late_checkin": "Spätzünderin",
    "neg_chat_warning": "Verbalakrobatin",
    "neg_dnf": "DNF-Sammlerin",
    "neg_offroad": "Offroad-Künstlerin",
    "neg_warmup_master": "Aufwärm-Spezialistin",
    "neg_mute_master": "Mute-Meisterin",
    "neg_keyboard_gymnastics": "Tastatur-Akrobatin",
    "neg_controller_lowbat": "Low-Battery-Heldin",
    "neg_lobby_tourist": "Lobby-Touristin",
    "neg_warmup_worldchamp": "Warmup-Weltmeisterin",
}


def apply_female_names(groups: list[dict], tiers: list[dict]) -> None:
    """``name_f`` an Gruppen und Stufen setzen - im Katalog selbst, vor dem Seed. Eine Stufe übernimmt die Form ihrer
    Gruppe samt Nummer („Schneekönig I“ → „Schneekönigin I“); eigene Stufen-Namen stehen in ``TIER_NAMES_F``."""
    by_code = {group["code"]: group for group in groups}
    for code, name_f in GROUP_NAMES_F.items():
        if code in by_code:
            by_code[code]["name_f"] = name_f
    for tier in tiers:
        if tier.get("code") in TIER_NAMES_F:
            tier["name_f"] = TIER_NAMES_F[tier["code"]]
            continue
        group = by_code.get(tier.get("group_code")) or {}
        name, group_name = str(tier.get("name") or ""), str(group.get("name") or "")
        if group.get("name_f") and group_name and name.startswith(group_name):
            tier["name_f"] = group["name_f"] + name[len(group_name):]
