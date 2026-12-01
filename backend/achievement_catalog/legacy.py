"""Achievement Catalog (Phase B v4) — Groups & Tiers.

Levels:
  1 = Bronze, 2 = Silber, 3 = Gold, 4 = Platin, 5 = Special-Rot.

Categories:
  match, tournament, fastlap, club, special, negative.

Negative/fun groups stay hidden until an award is earned; then only earned tiers are shown.
Special groups are admin-curated (public flag controls visibility).
"""

# ---------- GROUPS ----------
ACHIEVEMENT_GROUPS = [
    # --- Match (Spielen, Siegen) ---
    {"code": "match_master", "name": "Match Master", "category": "match", "icon": "swords",
     "accent_color": "#23AAE1", "description": "Sammle Matches im aktiven Wettbewerb.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 110},
    {"code": "victory_count", "name": "Sieger-Serie", "category": "match", "icon": "trophy",
     "accent_color": "#FFD700", "description": "Gewinne Matches gegen echte Gegner.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 111},
    {"code": "win_streak", "name": "Heißer Lauf", "category": "match", "icon": "flame",
     "accent_color": "#FF8A3D", "description": "Gewinne Matches in Folge.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 112},
    {"code": "clutch_master", "name": "Clutch Master", "category": "match", "icon": "sparkles",
     "accent_color": "#A855F7", "description": "Drehe Matches im Comeback.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 113},
    {"code": "fairplay", "name": "Fair Play", "category": "match", "icon": "heart-handshake",
     "accent_color": "#00FF88", "description": "Spiele Matches ohne Disputes.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 114},
    {"code": "marathoner", "name": "Marathon-Krieger", "category": "match", "icon": "timer",
     "accent_color": "#23AAE1", "description": "Spiele besonders lange Sessions.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 115},
    {"code": "early_bird_match", "name": "Frühaufsteher", "category": "match", "icon": "sun",
     "accent_color": "#FFD700", "description": "Match vor 08:00 Uhr.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 116},
    {"code": "night_owl_match", "name": "Nachteule", "category": "match", "icon": "moon",
     "accent_color": "#6D5BFF", "description": "Match zwischen 02:00–05:00 Uhr.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 117},

    # --- Turnier ---
    {"code": "tournament_veteran", "name": "Turnier-Veteran", "category": "tournament", "icon": "shield",
     "accent_color": "#23AAE1", "description": "Tritt bei mehreren Turnieren an.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 200},
    {"code": "tournament_champion", "name": "Champion", "category": "tournament", "icon": "crown",
     "accent_color": "#FFD700", "description": "Hol dir den ersten Platz.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 201},
    {"code": "podium_collector", "name": "Podium-Sammler", "category": "tournament", "icon": "medal",
     "accent_color": "#FFD700", "description": "Erreiche Top-3-Platzierungen.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 202},
    {"code": "multitalent", "name": "Multitalent", "category": "tournament", "icon": "layers",
     "accent_color": "#23AAE1", "description": "Tritt in verschiedenen Spielen an.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 203},
    {"code": "format_master", "name": "Format-Master", "category": "tournament", "icon": "git-branch",
     "accent_color": "#A855F7", "description": "Erfolge in verschiedenen Formaten (SE/DE/Swiss).",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 204},
    {"code": "checkin_streak", "name": "Verlässlich", "category": "tournament", "icon": "check-check",
     "accent_color": "#00FF88", "description": "Check-in pünktlich, mehrfach in Folge.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 205},
    {"code": "registration_speed", "name": "Schnellanmelder", "category": "tournament", "icon": "zap",
     "accent_color": "#FFD700", "description": "Sei früh dran bei Anmeldungen.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 206},
    {"code": "season_climber", "name": "Saison-Aufsteiger", "category": "tournament", "icon": "trending-up",
     "accent_color": "#23AAE1", "description": "Erreiche hohe Plätze in einer Saison.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 207},

    # --- Fast Lap ---
    {"code": "fastlap_volume", "name": "Lap Counter", "category": "fastlap", "icon": "flag",
     "accent_color": "#23AAE1", "description": "Sammle gültige Fast-Lap-Runden.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 300},
    {"code": "pole_position_collector", "name": "Pole-Sammler", "category": "fastlap", "icon": "trophy",
     "accent_color": "#FFD700", "description": "Bestzeiten auf verschiedenen Strecken.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 301},
    {"code": "sub_target_breaker", "name": "Sub-Target", "category": "fastlap", "icon": "timer",
     "accent_color": "#A855F7", "description": "Knacke Admin-Zielzeiten.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 302},
    {"code": "championship_top", "name": "Championship Top", "category": "fastlap", "icon": "crown",
     "accent_color": "#FFD700", "description": "Top-Platzierungen in der Championship.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 303},
    {"code": "track_master", "name": "Track Master", "category": "fastlap", "icon": "map",
     "accent_color": "#23AAE1", "description": "Befahre verschiedene Strecken aktiv.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 304},

    # --- Verein ---
    {"code": "membership_tenure", "name": "Im Rudel", "category": "club", "icon": "crown",
     "accent_color": "#FFD700", "description": "Vereinsmitgliedschaft & Loyalität.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 400},
    {"code": "event_attendance", "name": "Stammgast", "category": "club", "icon": "calendar-check",
     "accent_color": "#23AAE1", "description": "Nimm an Vereinsevents teil.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 401},
    {"code": "discord_active", "name": "Discord-Aktiv", "category": "club", "icon": "message-circle",
     "accent_color": "#5865F2", "description": "Aktive Beiträge in der Community.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 402},
    {"code": "team_founder", "name": "Team-Gründer", "category": "club", "icon": "users",
     "accent_color": "#A855F7", "description": "Gründe ein Team.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 403},
    {"code": "team_loyalty", "name": "Clan-Loyalität", "category": "club", "icon": "shield",
     "accent_color": "#23AAE1", "description": "Bleib einem Team treu.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 404},
    {"code": "platform_diversity", "name": "Plattform-Held", "category": "club", "icon": "cpu",
     "accent_color": "#23AAE1", "description": "Spiele auf mehreren Plattformen.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 405},
    {"code": "achievement_collector", "name": "Trophäenjäger", "category": "club", "icon": "trophy",
     "accent_color": "#FFD700", "description": "Schalte viele Achievements frei.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 406},

    # --- Special (admin-curated) ---
    {"code": "ehrenloewe", "name": "Ehrenlöwe", "category": "special", "icon": "crown",
     "accent_color": "#FF3B30", "description": "Hall of Fame — manuelle Ehrung durch den Vorstand.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 500},
    {"code": "gamers_heaven", "name": "Gamers Heaven", "category": "special", "icon": "rocket",
     "accent_color": "#FF3B30", "description": "Teilnahme am Gamers-Heaven-Event.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 501},
    {"code": "lan_founder", "name": "LAN Founder", "category": "special", "icon": "server",
     "accent_color": "#FF3B30", "description": "Erste LAN-Party des Vereins live dabei gewesen.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 502},
    {"code": "beta_tester", "name": "Beta-Tester", "category": "special", "icon": "flask",
     "accent_color": "#FF3B30", "description": "Hat die Plattform vor Launch getestet.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 503},
    {"code": "streamer_verified", "name": "Verified Streamer", "category": "special", "icon": "tv",
     "accent_color": "#9146FF", "description": "Offiziell verifizierter Streamer-Account.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 504},
    {"code": "sponsor_friend", "name": "Sponsor-Friend", "category": "special", "icon": "handshake",
     "accent_color": "#FF3B30", "description": "Vom Vorstand für Unterstützung gewürdigt.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 505},

    # --- Negative (intern, hidden) ---
    {"code": "neg_attendance", "name": "Anwesenheits-Mängel", "category": "negative", "icon": "user-x",
     "accent_color": "#FF3B30", "description": "Verpasste Termine, AFK & Co.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 900},
    {"code": "neg_fairplay", "name": "Fairplay-Verstöße", "category": "negative", "icon": "alert-octagon",
     "accent_color": "#FF3B30", "description": "Disputes, Toxic Behaviour, Verwarnungen.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 901},
    {"code": "neg_fastlap", "name": "Fast-Lap-Pannen", "category": "negative", "icon": "ban",
     "accent_color": "#FF3B30", "description": "Ungültige Runden, DNFs, Crashes.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 902},
    {"code": "neg_team", "name": "Team-Probleme", "category": "negative", "icon": "users-x",
     "accent_color": "#FF3B30", "description": "Team-bezogene negative Vorfälle.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 903},
    {"code": "neg_misc", "name": "Sonstige Mängel", "category": "negative", "icon": "frown",
     "accent_color": "#FF3B30", "description": "Verschiedene leichte Fauxpas.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 904},
]

# ---------- TIERS ----------
# levels: 1=Bronze, 2=Silber, 3=Gold, 4=Platin, 5=Special-Rot
def _t(code, group_code, level, name, description, *, condition_key=None,
       progress_target=None, points=10, icon=None, manual_only=False, member_only=False):
    return {
        "code": code, "group_code": group_code, "level": level,
        "name": name, "description": description,
        "condition_key": condition_key, "progress_target": progress_target,
        "points": points, "icon": icon, "manual_only": manual_only,
        "member_only": member_only,
    }


ACHIEVEMENT_TIERS = [
    # --- match_master: 10/30/75/150 matches played ---
    _t("match_master_b", "match_master", 1, "Match Master · Bronze", "Spiele 10 Matches.",
       condition_key="matches_played", progress_target=10, points=10, icon="swords"),
    _t("match_master_s", "match_master", 2, "Match Master · Silber", "Spiele 30 Matches.",
       condition_key="matches_played", progress_target=30, points=25, icon="swords"),
    _t("match_master_g", "match_master", 3, "Match Master · Gold", "Spiele 75 Matches.",
       condition_key="matches_played", progress_target=75, points=60, icon="swords"),
    _t("match_master_p", "match_master", 4, "Match Master · Platin", "Spiele 150 Matches.",
       condition_key="matches_played", progress_target=150, points=150, icon="swords"),

    # --- victory_count: 1/10/30/75 wins ---
    _t("victory_count_b", "victory_count", 1, "First Blood", "Gewinne dein erstes Match.",
       condition_key="matches_won", progress_target=1, points=10, icon="trophy"),
    _t("victory_count_s", "victory_count", 2, "Doppelte Krone", "Gewinne 10 Matches.",
       condition_key="matches_won", progress_target=10, points=25, icon="trophy"),
    _t("victory_count_g", "victory_count", 3, "Dauer-Gewinner", "Gewinne 30 Matches.",
       condition_key="matches_won", progress_target=30, points=60, icon="trophy"),
    _t("victory_count_p", "victory_count", 4, "Sieger-Maschine", "Gewinne 75 Matches.",
       condition_key="matches_won", progress_target=75, points=150, icon="trophy"),

    # --- win_streak: 3/5/8/12 in a row ---
    _t("win_streak_b", "win_streak", 1, "Drei in Folge", "Gewinne 3 Matches am Stück.",
       condition_key="match_streak_max", progress_target=3, points=15, icon="flame"),
    _t("win_streak_s", "win_streak", 2, "Heißer Lauf", "Gewinne 5 Matches am Stück.",
       condition_key="match_streak_max", progress_target=5, points=30, icon="flame"),
    _t("win_streak_g", "win_streak", 3, "Unaufhaltsam", "Gewinne 8 Matches am Stück.",
       condition_key="match_streak_max", progress_target=8, points=80, icon="flame"),
    _t("win_streak_p", "win_streak", 4, "Sturmreihe", "Gewinne 12 Matches am Stück.",
       condition_key="match_streak_max", progress_target=12, points=200, icon="flame"),

    # --- clutch_master: 1/3/7/15 clutches (event-driven) ---
    _t("clutch_master_b", "clutch_master", 1, "Clutch", "Comeback-Sieg.",
       condition_key="clutch_count", progress_target=1, points=15, icon="sparkles"),
    _t("clutch_master_s", "clutch_master", 2, "Drama-Held", "3 Comebacks.",
       condition_key="clutch_count", progress_target=3, points=35, icon="sparkles"),
    _t("clutch_master_g", "clutch_master", 3, "Comeback-King", "7 Comebacks.",
       condition_key="clutch_count", progress_target=7, points=80, icon="sparkles"),
    _t("clutch_master_p", "clutch_master", 4, "Mr. Houdini", "15 Comebacks.",
       condition_key="clutch_count", progress_target=15, points=200, icon="sparkles"),

    # --- fairplay: 5/20/50/100 dispute-free matches ---
    _t("fairplay_b", "fairplay", 1, "Fair Player", "5 Matches ohne Dispute.",
       condition_key="dispute_free_matches", progress_target=5, points=10, icon="heart-handshake"),
    _t("fairplay_s", "fairplay", 2, "Sportsmanship", "20 Matches ohne Dispute.",
       condition_key="dispute_free_matches", progress_target=20, points=30, icon="heart-handshake"),
    _t("fairplay_g", "fairplay", 3, "Fairplay-Vorbild", "50 Matches ohne Dispute.",
       condition_key="dispute_free_matches", progress_target=50, points=75, icon="heart-handshake"),
    _t("fairplay_p", "fairplay", 4, "Ritter-Modus", "100 Matches ohne Dispute.",
       condition_key="dispute_free_matches", progress_target=100, points=200, icon="heart-handshake"),

    # --- marathoner: long matches (>1h, >2h) — track via durations ---
    _t("marathoner_b", "marathoner", 1, "Langläufer", "Spiele ein Match >60 min.",
       condition_key="long_matches_60", progress_target=1, points=15, icon="timer"),
    _t("marathoner_s", "marathoner", 2, "Marathon", "Spiele ein Match >120 min.",
       condition_key="long_matches_120", progress_target=1, points=40, icon="timer"),
    _t("marathoner_g", "marathoner", 3, "Iron-Gamer", "5 Matches >120 min.",
       condition_key="long_matches_120", progress_target=5, points=100, icon="timer"),

    # --- early_bird_match / night_owl_match: single tier ---
    _t("early_bird_match_p", "early_bird_match", 1, "Erste Frühschicht", "Match zwischen 05–08 Uhr.",
       condition_key="matches_early", progress_target=1, points=15, icon="sun"),
    _t("night_owl_match_p", "night_owl_match", 1, "Erste Nachtschicht", "Match zwischen 02–05 Uhr.",
       condition_key="matches_late", progress_target=1, points=15, icon="moon"),

    # --- tournament_veteran: 1/5/15/40 ---
    _t("tournament_veteran_b", "tournament_veteran", 1, "Erste Anmeldung", "Tritt einem Turnier bei.",
       condition_key="tournaments_registered", progress_target=1, points=5, icon="shield"),
    _t("tournament_veteran_s", "tournament_veteran", 2, "Veteran I", "5 Turnier-Teilnahmen.",
       condition_key="tournaments_registered", progress_target=5, points=20, icon="shield"),
    _t("tournament_veteran_g", "tournament_veteran", 3, "Veteran II", "15 Turnier-Teilnahmen.",
       condition_key="tournaments_registered", progress_target=15, points=60, icon="shield"),
    _t("tournament_veteran_p", "tournament_veteran", 4, "Veteran III", "40 Turnier-Teilnahmen.",
       condition_key="tournaments_registered", progress_target=40, points=200, icon="shield"),

    # --- tournament_champion: 1/3/7/15 wins ---
    _t("champion_b", "tournament_champion", 1, "Turniersieger", "Gewinne ein Turnier.",
       condition_key="tournaments_won", progress_target=1, points=50, icon="crown"),
    _t("champion_s", "tournament_champion", 2, "Doppelter Champion", "Gewinne 3 Turniere.",
       condition_key="tournaments_won", progress_target=3, points=120, icon="crown"),
    _t("champion_g", "tournament_champion", 3, "Grand Champion", "Gewinne 7 Turniere.",
       condition_key="tournaments_won", progress_target=7, points=300, icon="crown"),
    _t("champion_p", "tournament_champion", 4, "Hall of Fame", "Gewinne 15 Turniere.",
       condition_key="tournaments_won", progress_target=15, points=600, icon="crown"),

    # --- podium_collector: 1/5/15/30 ---
    _t("podium_b", "podium_collector", 1, "Podium-Finisher", "Eine Top-3-Platzierung.",
       condition_key="podium_finishes", progress_target=1, points=25, icon="medal"),
    _t("podium_s", "podium_collector", 2, "Stamm-Podest", "5 Top-3-Platzierungen.",
       condition_key="podium_finishes", progress_target=5, points=80, icon="medal"),
    _t("podium_g", "podium_collector", 3, "Podest-König", "15 Top-3-Platzierungen.",
       condition_key="podium_finishes", progress_target=15, points=200, icon="medal"),
    _t("podium_p", "podium_collector", 4, "Podest-Legende", "30 Top-3-Platzierungen.",
       condition_key="podium_finishes", progress_target=30, points=400, icon="medal"),

    # --- multitalent: distinct games ---
    _t("multitalent_b", "multitalent", 1, "Wechselspieler", "2 verschiedene Spiele.",
       condition_key="distinct_games_registered", progress_target=2, points=15, icon="layers"),
    _t("multitalent_s", "multitalent", 2, "Multitalent", "3 verschiedene Spiele.",
       condition_key="distinct_games_registered", progress_target=3, points=30, icon="layers"),
    _t("multitalent_g", "multitalent", 3, "Allrounder", "5 verschiedene Spiele.",
       condition_key="distinct_games_registered", progress_target=5, points=75, icon="layers"),
    _t("multitalent_p", "multitalent", 4, "Universal-Held", "8 verschiedene Spiele.",
       condition_key="distinct_games_registered", progress_target=8, points=200, icon="layers"),

    # --- format_master: distinct formats ---
    _t("format_master_b", "format_master", 1, "Format-Anfänger", "Tritt in 2 Formaten an.",
       condition_key="distinct_formats", progress_target=2, points=15, icon="git-branch"),
    _t("format_master_s", "format_master", 2, "Format-Profi", "Tritt in 3 Formaten an.",
       condition_key="distinct_formats", progress_target=3, points=40, icon="git-branch"),
    _t("format_master_g", "format_master", 3, "Format-Master", "Tritt in 4 Formaten an.",
       condition_key="distinct_formats", progress_target=4, points=100, icon="git-branch"),

    # --- checkin_streak: 3/5/10 in a row ---
    _t("checkin_streak_b", "checkin_streak", 1, "Pünktlich", "3 Check-ins in Folge.",
       condition_key="checkins_in_a_row", progress_target=3, points=10, icon="check-check"),
    _t("checkin_streak_s", "checkin_streak", 2, "Verlässlich", "5 Check-ins in Folge.",
       condition_key="checkins_in_a_row", progress_target=5, points=30, icon="check-check"),
    _t("checkin_streak_g", "checkin_streak", 3, "Felsen", "10 Check-ins in Folge.",
       condition_key="checkins_in_a_row", progress_target=10, points=80, icon="check-check"),

    # --- registration_speed: registrations within first hour ---
    _t("registration_speed_b", "registration_speed", 1, "Schnell-Anmelder", "Eine schnelle Anmeldung.",
       condition_key="fast_registrations", progress_target=1, points=10, icon="zap"),
    _t("registration_speed_s", "registration_speed", 2, "Lichtgeschwindigkeit", "5 schnelle Anmeldungen.",
       condition_key="fast_registrations", progress_target=5, points=30, icon="zap"),

    # --- season_climber ---
    _t("season_climber_b", "season_climber", 1, "Saison Top 25", "Saison-Top-25.",
       condition_key="best_season_rank_inv", progress_target=25, points=40, icon="trending-up"),
    _t("season_climber_s", "season_climber", 2, "Saison Top 10", "Saison-Top-10.",
       condition_key="best_season_rank_inv", progress_target=10, points=80, icon="trending-up"),
    _t("season_climber_g", "season_climber", 3, "Saison Top 3", "Saison-Top-3.",
       condition_key="best_season_rank_inv", progress_target=3, points=200, icon="trending-up"),
    _t("season_climber_p", "season_climber", 4, "Saison-Champion", "Saison-Sieger.",
       condition_key="best_season_rank_inv", progress_target=1, points=500, icon="crown"),

    # --- fastlap_volume: 10/50/150/500 ---
    _t("fastlap_volume_b", "fastlap_volume", 1, "Erster Versuch", "10 gültige Runden.",
       condition_key="fastlap_valid_count", progress_target=10, points=10, icon="flag"),
    _t("fastlap_volume_s", "fastlap_volume", 2, "Stammfahrer", "50 gültige Runden.",
       condition_key="fastlap_valid_count", progress_target=50, points=40, icon="flag"),
    _t("fastlap_volume_g", "fastlap_volume", 3, "Vielfahrer", "150 gültige Runden.",
       condition_key="fastlap_valid_count", progress_target=150, points=120, icon="flag"),
    _t("fastlap_volume_p", "fastlap_volume", 4, "Lap-Maschine", "500 gültige Runden.",
       condition_key="fastlap_valid_count", progress_target=500, points=400, icon="flag"),

    # --- pole_position_collector: 1/3/7/15 distinct tracks with pole ---
    _t("pole_b", "pole_position_collector", 1, "Erste Pole", "1 Pole Position.",
       condition_key="pole_count", progress_target=1, points=20, icon="trophy"),
    _t("pole_s", "pole_position_collector", 2, "Stamm-Pole", "3 Pole Positions.",
       condition_key="pole_count", progress_target=3, points=60, icon="trophy"),
    _t("pole_g", "pole_position_collector", 3, "Pole-Master", "7 Pole Positions.",
       condition_key="pole_count", progress_target=7, points=150, icon="trophy"),
    _t("pole_p", "pole_position_collector", 4, "Pole-Legende", "15 Pole Positions.",
       condition_key="pole_count", progress_target=15, points=400, icon="trophy"),

    # --- sub_target_breaker ---
    _t("sub_target_b", "sub_target_breaker", 1, "Sub-Target", "Knacke 1 Zielzeit.",
       condition_key="sub_target_count", progress_target=1, points=30, icon="timer"),
    _t("sub_target_s", "sub_target_breaker", 2, "Sub-Master", "Knacke 5 Zielzeiten.",
       condition_key="sub_target_count", progress_target=5, points=100, icon="timer"),
    _t("sub_target_g", "sub_target_breaker", 3, "Sub-Legende", "Knacke 12 Zielzeiten.",
       condition_key="sub_target_count", progress_target=12, points=250, icon="timer"),

    # --- championship_top ---
    _t("championship_top_b", "championship_top", 1, "Championship Top 10", "Top-10-Platz Championship.",
       condition_key="best_championship_rank_inv", progress_target=10, points=40, icon="crown"),
    _t("championship_top_s", "championship_top", 2, "Championship Top 5", "Top-5 Championship.",
       condition_key="best_championship_rank_inv", progress_target=5, points=80, icon="crown"),
    _t("championship_top_g", "championship_top", 3, "Championship Top 3", "Podest Championship.",
       condition_key="best_championship_rank_inv", progress_target=3, points=200, icon="crown"),
    _t("championship_top_p", "championship_top", 4, "Championship Champion", "Championship-Sieger.",
       condition_key="best_championship_rank_inv", progress_target=1, points=500, icon="crown"),

    # --- track_master: distinct tracks driven ---
    _t("track_master_b", "track_master", 1, "Strecken-Sammler", "Fahre auf 3 Strecken.",
       condition_key="distinct_tracks", progress_target=3, points=15, icon="map"),
    _t("track_master_s", "track_master", 2, "Strecken-Profi", "Fahre auf 7 Strecken.",
       condition_key="distinct_tracks", progress_target=7, points=50, icon="map"),
    _t("track_master_g", "track_master", 3, "Welten-Tour", "Fahre auf 15 Strecken.",
       condition_key="distinct_tracks", progress_target=15, points=150, icon="map"),

    # --- membership_tenure: 0/90/180/365 days ---
    _t("membership_join", "membership_tenure", 1, "Offiziell im Rudel", "Offizielles Vereinsmitglied.",
       condition_key="membership_days", progress_target=1, points=50, icon="crown", member_only=True),
    _t("membership_silver", "membership_tenure", 2, "Mitgliedschaft Silber", "6 Monate Vereinsmitglied.",
       condition_key="membership_days", progress_target=180, points=100, icon="badge", member_only=True),
    _t("membership_gold", "membership_tenure", 3, "Mitgliedschaft Gold", "12 Monate Vereinsmitglied.",
       condition_key="membership_days", progress_target=365, points=200, icon="badge", member_only=True),
    _t("membership_platin", "membership_tenure", 4, "Mitgliedschaft Platin", "24 Monate Vereinsmitglied.",
       condition_key="membership_days", progress_target=730, points=400, icon="award", member_only=True),

    # --- event_attendance: 1/5/15/30 ---
    _t("event_attendance_b", "event_attendance", 1, "Erstes Event", "Eintritt zum ersten Event.",
       condition_key="events_attended", progress_target=1, points=10, icon="calendar-check"),
    _t("event_attendance_s", "event_attendance", 2, "Stammgast", "5 Events besucht.",
       condition_key="events_attended", progress_target=5, points=30, icon="calendar-check"),
    _t("event_attendance_g", "event_attendance", 3, "Inventar", "15 Events besucht.",
       condition_key="events_attended", progress_target=15, points=80, icon="calendar-check"),
    _t("event_attendance_p", "event_attendance", 4, "Vereins-Fixstern", "30 Events besucht.",
       condition_key="events_attended", progress_target=30, points=200, icon="calendar-check"),

    # --- discord_active: messages_sent (manual or via integration) ---
    _t("discord_active_b", "discord_active", 1, "Hallo Welt", "Erste Discord-Aktivität.",
       condition_key="discord_messages", progress_target=1, points=5, icon="message-circle"),
    _t("discord_active_s", "discord_active", 2, "Talker", "100 Discord-Nachrichten.",
       condition_key="discord_messages", progress_target=100, points=20, icon="message-circle"),
    _t("discord_active_g", "discord_active", 3, "Quasselstrippe", "500 Discord-Nachrichten.",
       condition_key="discord_messages", progress_target=500, points=80, icon="message-circle"),

    # --- team_founder: single ---
    _t("team_founder_p", "team_founder", 1, "Team gegründet", "Gründe ein eigenes Team.",
       condition_key="teams_founded", progress_target=1, points=30, icon="users"),

    # --- team_loyalty: days in same team ---
    _t("team_loyalty_b", "team_loyalty", 1, "Newcomer", "Erste 30 Tage im Team.",
       condition_key="team_days_max", progress_target=30, points=15, icon="shield"),
    _t("team_loyalty_s", "team_loyalty", 2, "Stamm", "180 Tage im Team.",
       condition_key="team_days_max", progress_target=180, points=50, icon="shield"),
    _t("team_loyalty_g", "team_loyalty", 3, "Veteran", "365 Tage im Team.",
       condition_key="team_days_max", progress_target=365, points=120, icon="shield"),
    _t("team_loyalty_p", "team_loyalty", 4, "Forever Clan", "730 Tage im Team.",
       condition_key="team_days_max", progress_target=730, points=300, icon="shield"),

    # --- platform_diversity ---
    _t("platform_diversity_b", "platform_diversity", 1, "Multi-Plattform", "2 Plattformen.",
       condition_key="distinct_platforms", progress_target=2, points=15, icon="cpu"),
    _t("platform_diversity_s", "platform_diversity", 2, "Plattform-Held", "3 Plattformen.",
       condition_key="distinct_platforms", progress_target=3, points=40, icon="cpu"),
    _t("platform_diversity_g", "platform_diversity", 3, "All-Rounder", "4+ Plattformen.",
       condition_key="distinct_platforms", progress_target=4, points=100, icon="cpu"),

    # --- achievement_collector: 5/15/30/60 ---
    _t("achievement_collector_b", "achievement_collector", 1, "Sammler", "5 Achievements.",
       condition_key="achievements_unlocked", progress_target=5, points=20, icon="trophy"),
    _t("achievement_collector_s", "achievement_collector", 2, "Trophäenjäger", "15 Achievements.",
       condition_key="achievements_unlocked", progress_target=15, points=50, icon="trophy"),
    _t("achievement_collector_g", "achievement_collector", 3, "Trophäen-König", "30 Achievements.",
       condition_key="achievements_unlocked", progress_target=30, points=120, icon="trophy"),
    _t("achievement_collector_p", "achievement_collector", 4, "Komplettist", "60 Achievements.",
       condition_key="achievements_unlocked", progress_target=60, points=300, icon="trophy"),

    # --- Special / manual-only awards ---
    _t("ehrenloewe_p", "ehrenloewe", 5, "Ehrenlöwe", "Manuelle Ehrung — Hall of Fame.",
       points=1000, icon="crown", manual_only=True),
    _t("gamers_heaven_p", "gamers_heaven", 5, "Gamers Heaven Teilnehmer", "Live beim Gamers-Heaven-Event dabei.",
       points=100, icon="rocket", manual_only=True),
    _t("lan_founder_p", "lan_founder", 5, "LAN Founder", "Erste LAN-Party live mitgemacht.",
       points=200, icon="server", manual_only=True),
    _t("beta_tester_p", "beta_tester", 5, "Beta-Tester", "Plattform vor Launch getestet.",
       points=150, icon="flask", manual_only=True),
    _t("streamer_verified_p", "streamer_verified", 5, "Verified Streamer", "Offiziell verifizierter Streamer.",
       points=80, icon="tv", manual_only=True),
    _t("sponsor_friend_p", "sponsor_friend", 5, "Sponsor-Friend", "Vom Vorstand für Unterstützung gewürdigt.",
       points=300, icon="handshake", manual_only=True),

    # --- Negative (intern, hidden) — single tier each ---
    _t("neg_afk", "neg_attendance", 1, "AFK-Legende", "Check-in verpasst.",
       condition_key="afk_count", progress_target=1, points=0, icon="user-x"),
    _t("neg_no_show", "neg_attendance", 1, "No-Show", "Turnier-Anmeldung ohne Antritt.",
       condition_key="no_show_count", progress_target=1, points=0, icon="user-x"),
    _t("neg_late_checkin", "neg_attendance", 1, "Spätzünder", "3+ verspätete Check-ins.",
       condition_key="late_checkins", progress_target=3, points=0, icon="clock"),
    _t("neg_ghost", "neg_attendance", 1, "Geist", "Mehrere Anmeldungen ohne je zu erscheinen.",
       condition_key="ghost_count", progress_target=2, points=0, icon="ghost"),

    _t("neg_dispute", "neg_fairplay", 1, "Streitwert", "Eröffneter Dispute.",
       condition_key="disputes_opened", progress_target=1, points=0, icon="alert-octagon"),
    _t("neg_dispute_loop", "neg_fairplay", 1, "Streit-Schleife", "5+ Disputes innerhalb einer Saison.",
       condition_key="disputes_opened_season", progress_target=5, points=0, icon="messages-square"),
    _t("neg_chat_warning", "neg_fairplay", 1, "Verbalakrobat", "Chat-Verwarnung erhalten.",
       condition_key="chat_warnings", progress_target=1, points=0, icon="message-square-warning"),
    _t("neg_rage_quit", "neg_fairplay", 1, "Rage Quitter", "Match abgebrochen <30 % Spielzeit.",
       condition_key="rage_quits", progress_target=1, points=0, icon="x-circle"),
    _t("neg_controller_throw", "neg_fairplay", 1, "Controller-Wurf", "Hardware-Schaden gemeldet.",
       condition_key="hardware_incidents", progress_target=1, points=0, icon="alert-octagon"),

    _t("neg_invalid_lap", "neg_fastlap", 1, "Wandmagnet", "5+ ungültige Runden in einer Challenge.",
       condition_key="invalid_laps_session", progress_target=5, points=0, icon="zap-off"),
    _t("neg_dnf", "neg_fastlap", 1, "DNF-Sammler", "5 DNFs in einer Saison.",
       condition_key="dnfs_season", progress_target=5, points=0, icon="x-octagon"),
    _t("neg_offroad", "neg_fastlap", 1, "Offroad-Künstler", "10+ Mal von der Strecke.",
       condition_key="offroad_count", progress_target=10, points=0, icon="map-off"),
    _t("neg_reverse", "neg_fastlap", 1, "Rückwärtsgang", "Komplette Runde rückwärts.",
       condition_key="reverse_lap_count", progress_target=1, points=0, icon="rotate-ccw"),
    _t("neg_slowest", "neg_fastlap", 1, "Schneckenrennen", "Langsamste Zeit auf einer Strecke.",
       condition_key="slowest_lap_count", progress_target=1, points=0, icon="snail"),
    _t("neg_ghost_lap", "neg_fastlap", 1, "Phantom-Runde", "Zeit gemeldet, aber kein Beweis.",
       condition_key="unproven_laps", progress_target=1, points=0, icon="cloud-off"),

    _t("neg_team_no_show", "neg_team", 1, "Geisterclan", "Komplettes Team nicht erschienen.",
       condition_key="team_no_show_count", progress_target=1, points=0, icon="ghost"),
    _t("neg_team_friendly_fire", "neg_team", 1, "Friendly-Fire-Champ", "3+ Teamkills in einem Match.",
       condition_key="team_kills", progress_target=3, points=0, icon="crosshair"),
    _t("neg_team_late", "neg_team", 1, "Verspäteter Clan", "Team verpasst Check-in komplett.",
       condition_key="team_late_count", progress_target=1, points=0, icon="clock"),
    _t("neg_team_revolving", "neg_team", 1, "Drehtür", "50%+ Member-Wechsel pro Saison.",
       condition_key="team_member_churn", progress_target=50, points=0, icon="door-open"),

    _t("neg_holzmedaille", "neg_misc", 1, "Holzmedaille", "Knapp am Podest vorbei: 4. Platz.",
       condition_key="rank_4_count", progress_target=1, points=0, icon="frown"),
    _t("neg_nullachter", "neg_misc", 1, "Null-Achter", "Verloren mit 0:8 oder schlechter.",
       condition_key="zero_eight_losses", progress_target=1, points=0, icon="frown"),
    _t("neg_tilt_master", "neg_misc", 1, "Tilt Master", "3 Niederlagen in Folge.",
       condition_key="loss_streak", progress_target=3, points=0, icon="alert-triangle"),
    _t("neg_warmup_master", "neg_misc", 1, "Aufwärm-Spezialist", "Warmup länger als Match.",
       condition_key="long_warmup_count", progress_target=1, points=0, icon="thermometer-snowflake"),
    _t("neg_snack_break", "neg_misc", 1, "Snack-Break-Pro", "Match-Pause länger als Match.",
       condition_key="long_break_count", progress_target=1, points=0, icon="cookie"),
]


# ---------- Phase B v4.1 — Catalog Expansion (extra tiers) ----------
ACHIEVEMENT_TIERS_EXTRA = [
    _t("discord_active_p", "discord_active", 4, "Quasselkönig", "2000 Discord-Nachrichten.",
       condition_key="discord_messages", progress_target=2000, points=200, icon="message-circle"),
    _t("track_master_p", "track_master", 4, "Welten-Konqueror", "Fahre auf 25 Strecken.",
       condition_key="distinct_tracks", progress_target=25, points=350, icon="map"),
    _t("marathoner_p", "marathoner", 4, "Eisenmensch", "10 Matches >120 min.",
       condition_key="long_matches_120", progress_target=10, points=250, icon="timer"),
    _t("format_master_p", "format_master", 4, "Format-Legende", "5 verschiedene Formate.",
       condition_key="distinct_formats", progress_target=5, points=200, icon="git-branch"),
    _t("platform_diversity_p", "platform_diversity", 4, "Cross-Platform-Gott", "5+ Plattformen.",
       condition_key="distinct_platforms", progress_target=5, points=250, icon="cpu"),
    _t("registration_speed_g", "registration_speed", 3, "Anmelde-Reflex", "15 schnelle Anmeldungen.",
       condition_key="fast_registrations", progress_target=15, points=80, icon="zap"),
    _t("registration_speed_p", "registration_speed", 4, "First in Line", "30 schnelle Anmeldungen.",
       condition_key="fast_registrations", progress_target=30, points=200, icon="zap"),
    _t("checkin_streak_p", "checkin_streak", 4, "Unzerstörbar", "20 Check-ins in Folge.",
       condition_key="checkins_in_a_row", progress_target=20, points=200, icon="check-check"),
    _t("tournament_veteran_legend", "tournament_veteran", 5, "Lebende Legende", "100 Turnier-Teilnahmen.",
       condition_key="tournaments_registered", progress_target=100, points=600, icon="award"),
    _t("podium_legend", "podium_collector", 5, "Podest-Mythos", "60 Top-3-Platzierungen.",
       condition_key="podium_finishes", progress_target=60, points=900, icon="medal"),
    _t("champion_legend", "tournament_champion", 5, "Unsterblicher", "30 Turniersiege.",
       condition_key="tournaments_won", progress_target=30, points=1500, icon="crown"),
    _t("match_master_legend", "match_master", 5, "Match-Mythos", "300 Matches.",
       condition_key="matches_played", progress_target=300, points=400, icon="swords"),
    _t("victory_count_legend", "victory_count", 5, "Sieger-Mythos", "150 Siege.",
       condition_key="matches_won", progress_target=150, points=400, icon="trophy"),
    _t("win_streak_legend", "win_streak", 5, "Unbesiegbar", "20 Siege in Folge.",
       condition_key="match_streak_max", progress_target=20, points=600, icon="flame"),
    _t("fairplay_legend", "fairplay", 5, "Ritter des Vereins", "250 Matches ohne Dispute.",
       condition_key="dispute_free_matches", progress_target=250, points=500, icon="heart-handshake"),
    _t("fastlap_volume_legend", "fastlap_volume", 5, "Lap-Mythos", "1000 gültige Runden.",
       condition_key="fastlap_valid_count", progress_target=1000, points=800, icon="flag"),
    _t("pole_legend", "pole_position_collector", 5, "Pole-Mythos", "30 Pole Positions.",
       condition_key="pole_count", progress_target=30, points=900, icon="trophy"),
    _t("achievement_collector_legend", "achievement_collector", 5, "Komplettist 100", "100 Achievements.",
       condition_key="achievements_unlocked", progress_target=100, points=600, icon="trophy"),
    _t("event_attendance_legend", "event_attendance", 5, "Vereins-Ikone", "60 Events besucht.",
       condition_key="events_attended", progress_target=60, points=400, icon="calendar-check"),
    _t("team_loyalty_legend", "team_loyalty", 5, "Lebenslange Treue", "1500 Tage im Team.",
       condition_key="team_days_max", progress_target=1500, points=600, icon="shield"),
    _t("early_bird_match_g", "early_bird_match", 3, "Morgenstern", "10 Matches vor 08:00 Uhr.",
       condition_key="matches_early", progress_target=10, points=80, icon="sun"),
    _t("night_owl_match_g", "night_owl_match", 3, "Eulen-Marathon", "10 Matches zwischen 02–05.",
       condition_key="matches_late", progress_target=10, points=80, icon="moon"),
]
ACHIEVEMENT_TIERS.extend(ACHIEVEMENT_TIERS_EXTRA)


# ---------- Phase B v4.1 — New Groups ----------
ACHIEVEMENT_GROUPS_V41 = [
    {"code": "community_helper", "name": "Community-Helfer", "category": "club", "icon": "hand-helping",
     "accent_color": "#00FF88", "description": "Hilf anderen Spielern in der Community.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 407},
    {"code": "event_host", "name": "Event-Gastgeber", "category": "club", "icon": "calendar-plus",
     "accent_color": "#FFD700", "description": "Organisiere oder hoste Events.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 408},
    {"code": "season_consistency", "name": "Saison-Konstanz", "category": "tournament", "icon": "calendar-check",
     "accent_color": "#23AAE1", "description": "Sei aktiv in mehreren Saisons hintereinander.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 208},
    {"code": "season_points", "name": "Ranglistenpunkte", "category": "tournament", "icon": "star",
     "accent_color": "#FFD700", "description": "Sammle Punkte durch Turnier- und Challenge-Platzierungen.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 209},
    {"code": "profile_completeness", "name": "Profil-Pflege", "category": "club", "icon": "user-check",
     "accent_color": "#A855F7", "description": "Halte dein Profil aktuell und vollständig.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 409},
    {"code": "tutorial", "name": "Onboarding", "category": "special", "icon": "graduation-cap",
     "accent_color": "#23AAE1", "description": "Tutorials & Onboarding-Schritte abgeschlossen.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 506},
]
ACHIEVEMENT_GROUPS.extend(ACHIEVEMENT_GROUPS_V41)

ACHIEVEMENT_TIERS_V41 = [
    _t("community_helper_b", "community_helper", 1, "Hilfsbereit", "5 hilfreiche Beiträge in der Community.",
       points=20, icon="hand-helping", manual_only=True),
    _t("community_helper_s", "community_helper", 2, "Community-Vorbild", "20 hilfreiche Beiträge.",
       points=60, icon="hand-helping", manual_only=True),
    _t("community_helper_g", "community_helper", 3, "Mentor", "50 hilfreiche Beiträge.",
       points=150, icon="hand-helping", manual_only=True),
    _t("community_helper_p", "community_helper", 4, "Säule der Community", "100+ hilfreiche Beiträge.",
       points=400, icon="hand-helping", manual_only=True),
    _t("event_host_b", "event_host", 1, "Event-Debüt", "Erstes Event organisiert.",
       points=30, icon="calendar-plus", manual_only=True),
    _t("event_host_s", "event_host", 2, "Event-Profi", "5 Events organisiert.",
       points=120, icon="calendar-plus", manual_only=True),
    _t("event_host_g", "event_host", 3, "Event-Maschine", "15 Events organisiert.",
       points=300, icon="calendar-plus", manual_only=True),
    _t("event_host_p", "event_host", 4, "Event-Legende", "30+ Events organisiert.",
       points=700, icon="calendar-plus", manual_only=True),
    _t("season_consistency_b", "season_consistency", 1, "Zwei Saisons", "Aktiv in 2 Saisons.",
       condition_key="seasons_active", progress_target=2, points=30, icon="calendar-check"),
    _t("season_consistency_s", "season_consistency", 2, "Stamm-Saisonist", "Aktiv in 4 Saisons.",
       condition_key="seasons_active", progress_target=4, points=80, icon="calendar-check"),
    _t("season_consistency_g", "season_consistency", 3, "Saison-Veteran", "Aktiv in 6 Saisons.",
       condition_key="seasons_active", progress_target=6, points=200, icon="calendar-check"),
    _t("season_consistency_p", "season_consistency", 4, "Ewig dabei", "Aktiv in 10 Saisons.",
       condition_key="seasons_active", progress_target=10, points=500, icon="calendar-check"),
    _t("season_points_b", "season_points", 1, "Erste Ranglistenpunkte", "Sammle 25 Jahrespunkte.",
       condition_key="season_points_total", progress_target=25, points=25, icon="star"),
    _t("season_points_s", "season_points", 2, "Punktesammler", "Sammle 100 Jahrespunkte.",
       condition_key="season_points_total", progress_target=100, points=75, icon="star"),
    _t("season_points_g", "season_points", 3, "Ranglisten-Jäger", "Sammle 250 Jahrespunkte.",
       condition_key="season_points_total", progress_target=250, points=180, icon="star"),
    _t("season_points_p", "season_points", 4, "Jahreswertungs-Elite", "Sammle 500 Jahrespunkte.",
       condition_key="season_points_total", progress_target=500, points=450, icon="star"),
    _t("profile_completeness_b", "profile_completeness", 1, "Erste Schritte", "Profil zu 50 % gepflegt.",
       condition_key="profile_completeness", progress_target=50, points=10, icon="user-check"),
    _t("profile_completeness_s", "profile_completeness", 2, "Gut aufgestellt", "Profil zu 75 %.",
       condition_key="profile_completeness", progress_target=75, points=25, icon="user-check"),
    _t("profile_completeness_g", "profile_completeness", 3, "Komplett", "Profil zu 100 %.",
       condition_key="profile_completeness", progress_target=100, points=80, icon="user-check"),
    _t("tutorial_completed", "tutorial", 5, "Onboarding bestanden", "Erste Tutorials erfolgreich abgeschlossen.",
       points=20, icon="graduation-cap", manual_only=True),
]
ACHIEVEMENT_TIERS.extend(ACHIEVEMENT_TIERS_V41)


# ---------- Phase B v4.2 - Level, Creator, Mentor & secret fun awards ----------
ACHIEVEMENT_GROUPS_V42 = [
    {"code": "level_progression", "name": "Level-Aufstieg", "category": "club", "icon": "badge-plus",
     "accent_color": "#FFD700", "description": "Steige durch Achievement-Punkte im Spielerlevel auf.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 410},
    {"code": "creator_spirit", "name": "Creator-Spirit", "category": "club", "icon": "clapperboard",
     "accent_color": "#FF3B30", "description": "Clips, Highlights und Content für die Community.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 411},
    {"code": "streamer_path", "name": "Streamer-Pfad", "category": "club", "icon": "radio",
     "accent_color": "#9146FF", "description": "Gehe live, streame Events und baue deine Zuschauerpräsenz aus.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 412},
    {"code": "mentor_path", "name": "Mentorenpfad", "category": "club", "icon": "hand-heart",
     "accent_color": "#00FF88", "description": "Hilf neuen Spielern beim Einstieg.",
     "public": True, "is_special": True, "is_negative": False, "sort_order": 413},
    {"code": "neg_fun", "name": "Geheime Fun-Awards", "category": "negative", "icon": "sparkles",
     "accent_color": "#FF3B30", "description": "Geheime Fun- und Negative-Awards.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 905},
]
ACHIEVEMENT_GROUPS.extend(ACHIEVEMENT_GROUPS_V42)

ACHIEVEMENT_TIERS_V42 = [
    _t("level_progression_2", "level_progression", 1, "Level 2", "Sammle 100 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=100, points=20, icon="badge-plus"),
    _t("level_progression_3", "level_progression", 2, "Level 3", "Sammle 400 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=400, points=40, icon="badge-plus"),
    _t("level_progression_4", "level_progression", 3, "Level 4", "Sammle 900 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=900, points=80, icon="badge-plus"),
    _t("level_progression_5", "level_progression", 4, "Level 5", "Sammle 1600 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=1600, points=160, icon="badge-plus"),
    _t("level_progression_6", "level_progression", 5, "Level 6", "Sammle 2500 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=2500, points=320, icon="badge-plus"),
    _t("level_progression_8", "level_progression", 5, "Level 8", "Sammle 4900 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=4900, points=450, icon="badge-plus"),
    _t("level_progression_10", "level_progression", 5, "Level 10", "Sammle 8100 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=8100, points=700, icon="badge-plus"),
    _t("level_progression_12", "level_progression", 5, "Level 12", "Sammle 12100 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=12100, points=1000, icon="badge-plus"),
    _t("level_progression_15", "level_progression", 5, "Level 15", "Sammle 19600 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=19600, points=1500, icon="badge-plus"),
    _t("level_progression_20", "level_progression", 5, "Level 20", "Sammle 36100 Achievement-Punkte.",
       condition_key="achievement_points", progress_target=36100, points=2500, icon="badge-plus"),

    _t("creator_clip_rookie", "creator_spirit", 1, "Clip-Rookie", "Ersten Community-Clip eingereicht.",
       points=25, icon="clapperboard", manual_only=True),
    _t("creator_highlight_maker", "creator_spirit", 2, "Highlight-Maker", "Mehrere starke Highlights geliefert.",
       points=75, icon="video", manual_only=True),
    _t("creator_storyteller", "creator_spirit", 3, "Storyteller", "Ein Event oder Turnier kreativ begleitet.",
       points=180, icon="film", manual_only=True),
    _t("creator_media_mvp", "creator_spirit", 4, "Media-MVP", "Prägt die Außendarstellung des Vereins.",
       points=450, icon="camera", manual_only=True),

    _t("streamer_first_live", "streamer_path", 1, "Erster Stream", "Gehe mit deinem verknüpften Twitch-Kanal live.",
       condition_key="twitch_live_sessions", progress_target=1, points=25, icon="radio"),
    _t("streamer_regular", "streamer_path", 2, "Live-Routine", "5 erkannte Twitch-Live-Sessions.",
       condition_key="twitch_live_sessions", progress_target=5, points=75, icon="radio"),
    _t("streamer_marathon", "streamer_path", 3, "Stream-Marathon", "10 Stunden erkannte Streamzeit.",
       condition_key="twitch_stream_minutes", progress_target=600, points=180, icon="timer"),
    _t("streamer_prime", "streamer_path", 4, "Prime Time", "50 Stunden erkannte Streamzeit.",
       condition_key="twitch_stream_minutes", progress_target=3000, points=450, icon="tv"),

    _t("mentor_welcome", "mentor_path", 1, "Willkommenshelfer", "Neuen Spieler beim Einstieg begleitet.",
       points=25, icon="hand-heart", manual_only=True),
    _t("mentor_coach", "mentor_path", 2, "Coach", "Mehrere Trainings oder Hilfestellungen gegeben.",
       points=80, icon="graduation-cap", manual_only=True),
    _t("mentor_squad_anchor", "mentor_path", 3, "Squad-Anker", "Regelmäßig für andere da.",
       points=220, icon="heart-handshake", manual_only=True),
    _t("mentor_legend", "mentor_path", 4, "Mentor-Legende", "Langfristig prägender Community-Mentor.",
       points=550, icon="crown", manual_only=True),

    _t("neg_wrong_lobby", "neg_fun", 1, "Falsche Lobby, richtiger Einsatz", "Geheimer Fun-Award.",
       points=0, icon="door-open", manual_only=True),
    _t("neg_mute_master", "neg_fun", 1, "Mute-Meister", "Geheimer Fun-Award.",
       points=0, icon="volume-x", manual_only=True),
    _t("neg_screenshot_missing", "neg_fun", 1, "Screenshot verschollen", "Geheimer Fun-Award.",
       points=0, icon="image-off", manual_only=True),
    _t("neg_patchday_victim", "neg_fun", 1, "Patchday-Opfer", "Geheimer Fun-Award.",
       points=0, icon="download-cloud", manual_only=True),
    _t("neg_cable_chaos", "neg_fun", 1, "Kabelsalat", "Geheimer Fun-Award.",
       points=0, icon="cable", manual_only=True),
    _t("neg_alt_tab_champion", "neg_fun", 1, "Alt-Tab-Champion", "Geheimer Fun-Award.",
       points=0, icon="monitor-x", manual_only=True),
    _t("neg_rulebook_speedrun", "neg_fun", 1, "Regelbuch-Speedrun", "Geheimer Fun-Award.",
       points=0, icon="book-open", manual_only=True),
    _t("neg_start_sleep", "neg_fun", 1, "Startampel verschlafen", "Geheimer Fun-Award.",
       points=0, icon="alarm-clock", manual_only=True),
    _t("neg_setup_curse", "neg_fun", 1, "Setup-Fluch", "Geheimer Fun-Award.",
       points=0, icon="wrench", manual_only=True),
    _t("neg_capslock_captain", "neg_fun", 1, "CAPSLOCK-Captain", "Geheimer Fun-Award.",
       points=0, icon="keyboard", manual_only=True),
]
ACHIEVEMENT_TIERS.extend(ACHIEVEMENT_TIERS_V42)

CONDITION_KEY_STATUS = {
    # Live: computed from current platform data in badges.compute_user_progress.
    "achievement_points": "live",
    "achievements_unlocked": "live",
    "distinct_formats": "live",
    "distinct_games_registered": "live",
    "distinct_platforms": "live",
    "distinct_tracks": "live",
    "events_attended": "live",
    "fastlap_valid_count": "live",
    "match_streak_max": "live",
    "matches_played": "live",
    "matches_won": "live",
    "membership_days": "live",
    "podium_finishes": "live",
    "pole_count": "live",
    "profile_completeness": "live",
    "rank_4_count": "live",
    "season_points_total": "live",
    "seasons_active": "live",
    "teams_founded": "live",
    "team_days_max": "live",
    "tournaments_registered": "live",
    "tournaments_won": "live",
    "twitch_live_sessions": "live",
    "twitch_stream_minutes": "live",

    # Counter: stored on the user, currently maintained by integration/admin tooling.
    "discord_messages": "counter",

    # Planned: visible catalog goals, but the exact data hook still has to be wired.
    "afk_count": "planned",
    "best_championship_rank_inv": "planned",
    "best_season_rank_inv": "planned",
    "chat_warnings": "planned",
    "checkins_in_a_row": "planned",
    "clutch_count": "planned",
    "dispute_free_matches": "planned",
    "disputes_opened": "planned",
    "disputes_opened_season": "planned",
    "dnfs_season": "planned",
    "fast_registrations": "planned",
    "ghost_count": "planned",
    "hardware_incidents": "planned",
    "invalid_laps_session": "planned",
    "late_checkins": "planned",
    "long_break_count": "planned",
    "long_matches_120": "planned",
    "long_matches_60": "planned",
    "long_warmup_count": "planned",
    "loss_streak": "planned",
    "matches_early": "planned",
    "matches_late": "planned",
    "no_show_count": "planned",
    "offroad_count": "planned",
    "rage_quits": "planned",
    "reverse_lap_count": "planned",
    "slowest_lap_count": "planned",
    "sub_target_count": "planned",
    "team_kills": "planned",
    "team_late_count": "planned",
    "team_member_churn": "planned",
    "team_no_show_count": "planned",
    "unproven_laps": "planned",
    "zero_eight_losses": "planned",
}


# ---------- Phase B v4.3 — Catalog Quality Pass ----------
# Keep seeded legacy codes stable, but hide concepts that do not make sense for
# normal users. Event creation is a club/admin workflow, not a player goal.
DEPRECATED_GROUP_CODES = {"event_host"}
for _group in ACHIEVEMENT_GROUPS:
    if _group["code"] in DEPRECATED_GROUP_CODES:
        _group.update({
            "public": False,
            "is_special": True,
            "description": "Archivierte System-Group. Nicht im öffentlichen Katalog anzeigen.",
        })

SPECIAL_GROUP_POLISH = {
    "ehrenloewe": {
        "name": "Ehrenlöwe",
        "accent_color": "#FFD700",
        "description": "Hall of Fame: besondere Ehrung durch den Vorstand.",
    },
    "gamers_heaven": {
        "name": "Gamers Heaven",
        "accent_color": "#23AAE1",
        "description": "Besondere Auszeichnung rund um Gamers-Heaven-Events.",
    },
    "lan_founder": {
        "name": "LAN-Pionier",
        "accent_color": "#FF8A3D",
        "description": "Bei einer prägenden LAN-Phase des Vereins dabei gewesen.",
    },
    "beta_tester": {
        "name": "Plattform-Pionier",
        "accent_color": "#A855F7",
        "description": "Hat die Plattform vor oder während wichtiger Releases getestet.",
    },
    "streamer_verified": {
        "name": "Offizieller Streamer",
        "accent_color": "#9146FF",
        "description": "Verifizierter Streamer mit gepflegter Twitch-Verknüpfung.",
    },
    "sponsor_friend": {
        "name": "Partner-Freund",
        "accent_color": "#00FF88",
        "description": "Besondere Unterstützung für Verein, Partner oder Sponsorenaktionen.",
    },
    "tutorial": {
        "name": "Onboarding",
        "accent_color": "#23AAE1",
        "description": "Wichtige Einstiegsschritte und Plattform-Einführung abgeschlossen.",
    },
    "creator_spirit": {
        "name": "Creator-Spirit",
        "accent_color": "#E4405F",
        "description": "Clips, Highlights und Content für Community und Außenauftritt.",
    },
    "mentor_path": {
        "name": "Mentorenpfad",
        "accent_color": "#00FF88",
        "description": "Begleitet neue Spieler und stärkt die Community.",
    },
}
for _group in ACHIEVEMENT_GROUPS:
    if _group["code"] in SPECIAL_GROUP_POLISH:
        _group.update(SPECIAL_GROUP_POLISH[_group["code"]])

# Anything that is not wired to live/counter data is made manual instead of
# showing as a grey planned goal. Manual awards still fully work through admin.
for _tier in ACHIEVEMENT_TIERS:
    _ck = _tier.get("condition_key")
    if _ck and CONDITION_KEY_STATUS.get(_ck) == "planned":
        _tier["manual_only"] = True
        _tier["condition_key"] = None
        _tier["progress_target"] = None
        if "manuell" not in (_tier.get("description") or "").lower():
            _tier["description"] = f"{_tier.get('description') or 'Besondere Situation.'} Wird vom Team manuell vergeben."

SPECIAL_TIER_POLISH = {
    "lan_founder_p": ("LAN-Pionier", "Bei einer prägenden LAN-Phase des Vereins live dabei gewesen."),
    "beta_tester_p": ("Plattform-Pionier", "Hat die Plattform vor oder während wichtiger Releases getestet."),
    "streamer_verified_p": ("Offizieller Streamer", "Vom Team als offizieller Streamer bestätigt."),
    "sponsor_friend_p": ("Partner-Freund", "Für besondere Unterstützung rund um Partner oder Sponsorenaktionen gewürdigt."),
    "creator_highlight_maker": ("Highlight-Maker", "Mehrere starke Highlights für Community oder Socials geliefert."),
    "creator_storyteller": ("Storyteller", "Ein Event, Turnier oder Vereinsmoment kreativ begleitet."),
    "creator_media_mvp": ("Media-MVP", "Prägt die Außendarstellung des Vereins sichtbar mit."),
    "mentor_welcome": ("Willkommenshelfer", "Neuen Spielern den Einstieg erleichtert."),
    "mentor_squad_anchor": ("Squad-Anker", "Regelmäßig für andere da und verlässlich im Support."),
}
for _tier in ACHIEVEMENT_TIERS:
    if _tier["code"] in SPECIAL_TIER_POLISH:
        _tier["name"], _tier["description"] = SPECIAL_TIER_POLISH[_tier["code"]]

# Negative/fun awards are secret. Seit #2741 (Fabian, 01.12.2026) bringen sie keine Punkte: 0 Pkt., wie in der Demo.
for _group in ACHIEVEMENT_GROUPS:
    if _group.get("is_negative"):
        _group["public"] = False
for _tier in ACHIEVEMENT_TIERS:
    _group = next((g for g in ACHIEVEMENT_GROUPS if g["code"] == _tier["group_code"]), {})
    if _group.get("is_negative"):
        _tier["manual_only"] = True
        _tier["condition_key"] = None
        _tier["progress_target"] = None
        _tier["points"] = 0


ACHIEVEMENT_GROUPS_V43 = [
    {"code": "platform_identity", "name": "Account-Identität", "category": "club", "icon": "id-card",
     "accent_color": "#23AAE1", "description": "Pflege Profil, Plattformen und öffentliche Identität.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 414},
    {"code": "community_presence", "name": "Community-Präsenz", "category": "club", "icon": "users-round",
     "accent_color": "#00FF88", "description": "Zeige Aktivität über Discord, Teams und Profilpflege.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 415},
    {"code": "stream_growth", "name": "Stream-Wachstum", "category": "club", "icon": "broadcast",
     "accent_color": "#9146FF", "description": "Twitch-Sessions und Streamzeit über die Live-Erkennung.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 416},
    {"code": "grind_legend", "name": "Langzeit-Grind", "category": "match", "icon": "dumbbell",
     "accent_color": "#A855F7", "description": "Sehr langfristige Match- und Turnier-Meilensteine.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 118},
    {"code": "fastlap_elite", "name": "Fast-Lap-Elite", "category": "fastlap", "icon": "gauge",
     "accent_color": "#FFD700", "description": "Langfristige Bestzeiten, Strecken und gültige Runden.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 305},
    {"code": "neg_secret_fun", "name": "Geheime Patzer", "category": "negative", "icon": "badge-alert",
     "accent_color": "#FF3B30", "description": "Geheime Fun-/Negative-Awards. Werden erst nach Vergabe sichtbar.",
     "public": False, "is_special": False, "is_negative": True, "sort_order": 906},
]
ACHIEVEMENT_GROUPS.extend(ACHIEVEMENT_GROUPS_V43)


def _add_generated_tiers():
    public_specs = []
    public_specs.extend([
        ("level_progression", "achievement_points", target, f"Level {level}", f"Erreiche Level {level} durch Achievement-Punkte.", 0, "badge-plus")
        for level, target in [
            (25, 57600), (30, 84100), (35, 115600), (40, 152100), (50, 240100),
            (60, 348100), (75, 547600), (90, 792100), (110, 1188100), (130, 1664100),
            (150, 2220100), (175, 3062600), (200, 3960100), (250, 6200100), (300, 8940100),
        ]
    ])
    public_specs.extend([
        ("achievement_collector", "achievements_unlocked", target, name, f"Schalte {target} Achievements frei.", points, "trophy")
        for target, name, points in [
            (125, "Katalog-Kenner", 350), (150, "Badge-Jäger", 450), (175, "Sammlungsdrang", 550),
            (200, "Archiv-Füller", 650), (250, "Trophäen-Archiv", 800), (300, "Achievement-Maschine", 1000),
            (400, "Sammler-Elite", 1300), (500, "Katalog-Legende", 1600), (750, "Mythos-Sammler", 2200), (1000, "Alles gesehen", 3000),
        ]
    ])
    public_specs.extend([
        ("grind_legend", "matches_played", target, name, f"Spiele {target} Matches.", points, "swords")
        for target, name, points in [
            (500, "Queue-Stammspieler", 550), (750, "Match-Grinder", 850), (1000, "Tausender-Club", 1200), (1500, "Endlos-Queue", 1800),
        ]
    ])
    public_specs.extend([
        ("grind_legend", "matches_won", target, name, f"Gewinne {target} Matches.", points, "trophy")
        for target, name, points in [
            (250, "Win-Spezialist", 600), (400, "Sieg-Routine", 900), (600, "Winner Mindset", 1400), (1000, "Siegesmonument", 2400),
        ]
    ])
    public_specs.extend([
        ("grind_legend", "match_streak_max", target, name, f"Gewinne {target} Matches in Folge.", points, "flame")
        for target, name, points in [
            (25, "Feuerlauf", 800), (30, "Streak-Baron", 1200), (40, "Unantastbar", 1800), (50, "Perfect Storm", 2600),
        ]
    ])
    public_specs.extend([
        ("tournament_veteran", "tournaments_registered", target, name, f"Nimm an {target} Turnieren teil.", points, "shield")
        for target, name, points in [
            (150, "Turnier-Dauerkarte", 700), (200, "Bracket-Bewohner", 1000), (300, "Arena-Stammgast", 1600), (500, "Turnier-Inventar", 2600),
        ]
    ])
    public_specs.extend([
        ("tournament_champion", "tournaments_won", target, name, f"Gewinne {target} Turniere.", points, "crown")
        for target, name, points in [
            (40, "Champion-Veteran", 1800), (60, "Titeljäger", 2600), (100, "Kronensammler", 4200), (150, "Champion-Mythos", 6500),
        ]
    ])
    public_specs.extend([
        ("podium_collector", "podium_finishes", target, name, f"Erreiche {target} Podestplätze.", points, "medal")
        for target, name, points in [
            (90, "Podest-Dauerkarte", 1200), (120, "Medal-Magnet", 1800), (200, "Podium-Legende", 3000), (300, "Podest-Mythos Ultra", 4800),
        ]
    ])
    public_specs.extend([
        ("fastlap_elite", "fastlap_valid_count", target, name, f"Reiche {target} gültige Fast-Lap-Zeiten ein.", points, "flag")
        for target, name, points in [
            (1500, "Rundenwerk", 1100), (2500, "Lap-Fabrik", 1800), (5000, "Zeitjäger Ultra", 3400), (10000, "Endurance Driver", 7000),
        ]
    ])
    public_specs.extend([
        ("fastlap_elite", "pole_count", target, name, f"Halte {target} Pole Positions.", points, "gauge")
        for target, name, points in [
            (50, "Pole-Elite", 1500), (75, "Qualifying-König", 2300), (100, "One-Lap-Gott", 3400), (150, "Pole-Mythos Ultra", 5200),
        ]
    ])
    public_specs.extend([
        ("fastlap_elite", "distinct_tracks", target, name, f"Fahre auf {target} unterschiedlichen Strecken.", points, "map")
        for target, name, points in [
            (35, "Streckenreisender", 600), (50, "Track-Sammler", 1000), (75, "Weltkarte voll", 1600), (100, "Global Hotlapper", 2500),
        ]
    ])
    public_specs.extend([
        ("stream_growth", "twitch_live_sessions", target, name, f"Gehe {target} Mal mit verknüpftem Twitch live.", points, "radio")
        for target, name, points in [
            (10, "Stream-Rhythmus", 150), (25, "Live-Stammplatz", 350), (50, "On-Air-Routine", 700), (100, "Broadcast-Legende", 1500),
        ]
    ])
    public_specs.extend([
        ("stream_growth", "twitch_stream_minutes", target, name, f"Sammle {target // 60} Stunden erkannte Streamzeit.", points, "tv")
        for target, name, points in [
            (6000, "Hundert Stunden Live", 800), (15000, "Stream-Grinder", 1500), (30000, "Broadcast-Marathon", 2800), (60000, "Live-Mythos", 5200),
        ]
    ])
    public_specs.extend([
        ("community_presence", "discord_messages", target, name, f"Sammle {target} Discord-Nachrichten im Counter.", points, "message-circle")
        for target, name, points in [
            (5000, "Discord-Stammgast", 400), (10000, "Voice-of-Community", 800), (25000, "Chat-Legende", 1800), (50000, "Discord-Mythos", 3500),
        ]
    ])
    public_specs.extend([
        ("platform_identity", "profile_completeness", 100, "Profil poliert", "Halte dein Profil vollständig gepflegt.", 120, "user-check"),
        ("platform_identity", "distinct_platforms", 3, "Multi-Setup", "Pflege 3 Plattformen im Profil.", 60, "cpu"),
        ("platform_identity", "distinct_platforms", 4, "Setup-Sammler", "Pflege 4 Plattformen im Profil.", 120, "cpu"),
        ("platform_identity", "distinct_platforms", 6, "Hardware-Wanderer", "Pflege 6 Plattformen im Profil.", 240, "cpu"),
        ("community_presence", "teams_founded", 1, "Team-Captain", "Gründe oder leite dein erstes Team.", 80, "users"),
        ("community_presence", "team_days_max", 365, "Team-Jahrestag", "Bleibe 365 Tage in einem Team.", 180, "shield"),
        ("community_presence", "team_days_max", 730, "Zwei Jahre Teamtreue", "Bleibe 730 Tage in einem Team.", 360, "shield"),
        ("community_presence", "team_days_max", 1095, "Drei Jahre Teamtreue", "Bleibe 1095 Tage in einem Team.", 600, "shield"),
        ("community_presence", "events_attended", 100, "Event-Legende", "Besuche 100 eingetragene Vereinsevents.", 800, "calendar-check"),
        ("season_consistency", "seasons_active", 15, "Saison-Dauerläufer", "Sei in 15 Saisons aktiv.", 900, "calendar-check"),
        ("season_points", "season_points_total", 1000, "Punkte-Elite", "Sammle 1000 Jahrespunkte.", 900, "star"),
        ("season_points", "season_points_total", 2500, "Ranglisten-Mythos", "Sammle 2500 Jahrespunkte.", 2000, "star"),
        ("multitalent", "distinct_games_registered", 10, "Zehnkampf-Gamer", "Tritt in 10 verschiedenen Spielen an.", 350, "layers"),
        ("multitalent", "distinct_games_registered", 15, "Game-Hopper Elite", "Tritt in 15 verschiedenen Spielen an.", 700, "layers"),
        ("format_master", "distinct_formats", 6, "Format-Architekt", "Tritt in 6 verschiedenen Turnierformaten an.", 450, "git-branch"),
        ("format_master", "distinct_formats", 8, "Bracket-Chamäleon", "Tritt in 8 verschiedenen Turnierformaten an.", 900, "git-branch"),
    ])

    for idx, (group, key, target, name, desc, points, icon) in enumerate(public_specs, start=1):
        code = f"v43_{group}_{key}_{target}".replace("-", "_")
        ACHIEVEMENT_TIERS.append(_t(code, group, 5, name, desc,
                                    condition_key=key, progress_target=target,
                                    points=points, icon=icon))

    negative_specs = [
        ("neg_stream_muted", "Stumm auf Sendung", "Der Stream lief, aber niemand hat dich gehört.", "mic-off"),
        ("neg_wrong_game", "Falsches Spiel gestartet", "Bereit fürs Match, nur im falschen Game.", "gamepad-2"),
        ("neg_bracket_blind", "Bracket übersehen", "Der Gegner stand schon lange fest.", "eye-off"),
        ("neg_ping_panic", "Ping-Panik", "Die Verbindung war heute dein Bossfight.", "wifi-off"),
        ("neg_keyboard_gymnastics", "Tastatur-Akrobat", "Mehr Shortcuts als Spielzüge.", "keyboard"),
        ("neg_controller_lowbat", "Low-Battery-Held", "Controllerakku zur perfekten Zeit leer.", "battery-low"),
        ("neg_last_second_update", "Update in letzter Sekunde", "Patch startet genau vor dem Match.", "download"),
        ("neg_rule_question_loop", "Regelfrage-Schleife", "Die Antwort stand schon im Regelwerk.", "book-open"),
        ("neg_wrong_car", "Falsches Setup, voller Einsatz", "Mit dem falschen Auto trotzdem los.", "car"),
        ("neg_boxenfunk_chaos", "Boxenfunk-Chaos", "Kommunikation mit besonderem Unterhaltungswert.", "radio"),
        ("neg_photo_finish_fail", "Fotofinish verpasst", "Screenshot oder Beweis kam zu spät.", "image-off"),
        ("neg_lobby_tourist", "Lobby-Tourist", "Kurz überall, nur nicht dort wo nötig.", "map-pin-off"),
        ("neg_capslock_strategy", "CAPSLOCK-Strategie", "Taktik wurde sehr deutlich kommuniziert.", "megaphone"),
        ("neg_snack_meta", "Snack-Meta", "Der Snack war wichtiger als der Start.", "cookie"),
        ("neg_warmup_worldchamp", "Warmup-Weltmeister", "Im Warmup unschlagbar, im Match menschlich.", "flame"),
        ("neg_setup_jenga", "Setup-Jenga", "Ein Kabel und alles wurde spannend.", "cable"),
    ]
    for idx, (code, name, desc, icon) in enumerate(negative_specs, start=1):
        # Geheime Patzer bringen wie alle Negativ-Stufen keine Punkte (#2741).
        ACHIEVEMENT_TIERS.append(_t(code, "neg_secret_fun", 1, name, desc,
                                    points=0, icon=icon, manual_only=True))


_add_generated_tiers()

ACHIEVEMENT_GROUPS_COMMUNITY_EXPANSION = [
    {"code": "social_network", "name": "Vernetzt", "category": "club", "icon": "user-plus",
     "accent_color": "#00FF88", "description": "Freundschaften und direkte Community-Kontakte auf der Plattform.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 417},
    {"code": "platform_chat", "name": "Plattform-Chat", "category": "club", "icon": "messages-square",
     "accent_color": "#23AAE1", "description": "Aktivität in Direktnachrichten, Teamchat, Turnierchat und Matchchat.",
     "public": True, "is_special": False, "is_negative": False, "sort_order": 418},
]
ACHIEVEMENT_GROUPS.extend(ACHIEVEMENT_GROUPS_COMMUNITY_EXPANSION)

ACHIEVEMENT_TIERS_COMMUNITY_EXPANSION = [
    _t("social_network_b", "social_network", 1, "Erster Kontakt", "Schließe 1 Freundschaft auf der Plattform.",
       condition_key="friends_count", progress_target=1, points=10, icon="user-plus"),
    _t("social_network_s", "social_network", 2, "Kontaktliste", "Schließe 5 Freundschaften.",
       condition_key="friends_count", progress_target=5, points=30, icon="users"),
    _t("social_network_g", "social_network", 3, "Community-Kreis", "Schließe 15 Freundschaften.",
       condition_key="friends_count", progress_target=15, points=80, icon="users-round"),
    _t("social_network_p", "social_network", 4, "Gut vernetzt", "Schließe 30 Freundschaften.",
       condition_key="friends_count", progress_target=30, points=180, icon="network"),
    _t("platform_chat_dm_b", "platform_chat", 1, "Erste DM", "Sende deine erste Direktnachricht.",
       condition_key="direct_messages_sent", progress_target=1, points=10, icon="message-square"),
    _t("platform_chat_team_b", "platform_chat", 1, "Teamfunk", "Schreibe 10 Nachrichten im Teamchat.",
       condition_key="team_chat_messages_sent", progress_target=10, points=20, icon="messages-square"),
    _t("platform_chat_b", "platform_chat", 1, "Chat aktiv", "Schreibe 25 Plattform-Nachrichten.",
       condition_key="community_messages_sent", progress_target=25, points=25, icon="message-circle"),
    _t("platform_chat_s", "platform_chat", 2, "Gesprächsstoff", "Schreibe 100 Plattform-Nachrichten.",
       condition_key="community_messages_sent", progress_target=100, points=60, icon="messages-square"),
    _t("platform_chat_g", "platform_chat", 3, "Community-Stimme", "Schreibe 500 Plattform-Nachrichten.",
       condition_key="community_messages_sent", progress_target=500, points=180, icon="message-circle"),
    _t("platform_chat_p", "platform_chat", 4, "Chat-Zentrale", "Schreibe 1500 Plattform-Nachrichten.",
       condition_key="community_messages_sent", progress_target=1500, points=420, icon="radio"),
]
ACHIEVEMENT_TIERS.extend(ACHIEVEMENT_TIERS_COMMUNITY_EXPANSION)

CONDITION_KEY_STATUS.update({
    "friends_count": "live",
    "direct_messages_sent": "live",
    "team_chat_messages_sent": "live",
    "match_chat_messages_sent": "live",
    "tournament_chat_messages_sent": "live",
    "community_messages_sent": "live",
})

GROUP_BY_CODE = {g["code"]: g for g in ACHIEVEMENT_GROUPS}
TIER_BY_CODE = {t["code"]: t for t in ACHIEVEMENT_TIERS}


# ---------- Taxonomy rework: sensible category assignment ----------
# Display-only override applied at seed time (does not touch tier->group links
# or existing awards). Splits the former catch-all "club" bucket into Verein /
# Team / Community so groups land in a meaningful section.
CATEGORY_OVERRIDES = {
    # Team membership & loyalty
    "team_founder": "team",
    "team_loyalty": "team",
    # Community: social graph, chat, helping, hosting, presence
    "discord_active": "community",
    "community_helper": "community",
    "event_host": "community",
    "community_presence": "community",
    "social_network": "community",
    "platform_chat": "community",
    "mentor_path": "community",
    # Streaming & content creation — NOT the club
    "stream_growth": "content",
    "streamer_path": "content",
    "creator_spirit": "content",
    # Profile / account progression
    "level_progression": "progression",
    "achievement_collector": "progression",
    "platform_identity": "progression",
    "profile_completeness": "progression",
    "platform_diversity": "progression",
    # "club" (Verein) now only real club membership: membership_tenure, event_attendance
}


def apply_category_overrides(group: dict) -> dict:
    """Return the group with its category remapped per CATEGORY_OVERRIDES."""
    override = CATEGORY_OVERRIDES.get(group.get("code"))
    if override:
        return {**group, "category": override}
    return group
