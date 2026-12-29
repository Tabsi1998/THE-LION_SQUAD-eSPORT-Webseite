"""Erfolgskatalog (#611): der alte Katalog v4 (``legacy``) mit der neuen Stufenleiter aus ``materials``
versehen - jede Stufe trägt Material, Rang, Namen und Farbe, jede Gruppe eine Kategorie v2 und das
Kennzeichen ``hidden``. Die Kataloge A–D (#612–#615) ersetzen die alten Gruppen Stück für Stück; die
Abbildung alt → neu steht in ``migration_map`` und wird beim Start angewendet. Katalog E (#678) bringt die
Saison-Fundstücke dazu, Katalog F (#1750) die externen Wettbewerbe, Katalog G (#2691) acht neue Erfolge,
Katalog H (#3018) den Erfolg zum Mini-Spiel Löwen-Sprung, Katalog I (#1670) den Sieg in der Live-Abstimmung.
"""
from .legacy import (  # noqa: F401 - Namen bleiben für alle Aufrufer gleich
    ACHIEVEMENT_GROUPS, ACHIEVEMENT_TIERS, CONDITION_KEY_STATUS, CATEGORY_OVERRIDES,
    DEPRECATED_GROUP_CODES, SPECIAL_GROUP_POLISH, SPECIAL_TIER_POLISH,
)
from .materials import (  # noqa: F401
    CATEGORIES, LADDERS, LEGACY_CATEGORY_MAP, MATERIALS, MATERIAL_ORDER, annotate_group, annotate_tier,
    category_v2, ladder_targets, legacy_level, material_color, material_color_int, material_for_legacy,
    material_name, material_points, material_rank, tier,
)
from .migration_map import GROUP_MAPPING  # noqa: F401
from .catalog_a import GROUPS_A, REDEFINED, REPLACED, TIERS_A  # noqa: F401
from .catalog_b import GROUPS_B, TIERS_B  # noqa: F401
from .catalog_b import REDEFINED as REDEFINED_B, REPLACED as REPLACED_B  # noqa: F401
from .catalog_c import GROUPS_C, TIERS_C  # noqa: F401
from .catalog_c import REDEFINED as REDEFINED_C, REPLACED as REPLACED_C  # noqa: F401
from .catalog_d import GROUPS_D, TIERS_D  # noqa: F401
from .catalog_d import REDEFINED as REDEFINED_D, REPLACED as REPLACED_D  # noqa: F401
from .catalog_e import GROUPS_E, TIERS_E  # noqa: F401
from .catalog_f import GROUPS_F, TIERS_F  # noqa: F401
from .catalog_g import GROUPS_G, TIERS_G  # noqa: F401
from .catalog_h import GROUPS_H, TIERS_H  # noqa: F401
from .catalog_i import GROUPS_I, TIERS_I  # noqa: F401
from .female_names import GROUP_NAMES_F, TIER_NAMES_F, apply_female_names  # noqa: F401

# Zähler aus services/achievement_counters.py (#616): alle live, die Prüfung verlangt bekannte Schlüssel.
COUNTER_KEYS_V2 = (
    "halloween_pumpkin", "snowflakes_clicked", "online_at_new_year", "konami_found", "lost_404", "logo_clicks", "explorer_done",
    "calendar_subscribed", "member_card_added", "app_days", "onboarding_completed", "advent_doors_opened", "easter_eggs_found", "easter_hunts_completed",
    "discord_linked", "discord_guilds_joined", "twitch_linked", "youtube_linked", "tiktok_linked", "linked_accounts", "avatar_and_banner", "bio_and_socials",
    "email_verified", "passkey_registered", "notification_prefs_saved", "privacy_reviewed", "newsletter_subscribed", "push_enabled",
    "account_years", "login_streak_max", "level", "prestige_stars", "birthday_logins", "hidden_unlocked", "categories_completed",
    "prizes_received", "tournaments_staffed_completed", "seed_one_count", "tournaments_completed", "fast_registrations", "first_checkins",
    "top8_finishes", "finals_played", "matches_before_9", "matches_after_23", "weekend_matches", "same_opponent_max", "upsets",
    "commendations_received", "commendations_given", "team_size_max", "team_profile_complete", "captain_days", "team_level_max",
    "team_tournaments_played", "events_hosted_completed", "club_events_attended", "season_top10_finishes", "season_wins", "news_read",
    "streams_watched", "reports_actioned",
    # Katalog A (#612): Serien, Karten, Pünktlichkeit, Dispute, Turnierläufe
    "win_rate_qualified", "comebacks", "clean_sheets", "distinct_maps", "full_distance_series", "deciders_won",
    "matches_ready_on_time", "results_reported_accepted", "dispute_free_streak", "tournaments_completed_no_forfeit",
    "checkin_streak", "lower_bracket_top4", "tournaments_won_undefeated", "group_stage_firsts", "streamed_matches",
    "disputes_resolved_as_staff", "bracket_resets_won",
    # Katalog B (#613): Fast Lap, Saison, Team
    "pb_improvements", "sub_target_laps", "track_records_held", "consistent_sessions", "championship_top3", "grand_prix_entries",
    "season_climbs_10", "seasons_fully_played", "season_openers_played", "team_match_wins", "team_invites_accepted",
    # Katalog C (#614): Community, Creator, Profil
    "discord_messages", "community_messages_sent", "gallery_uploads_approved", "stickers_collected", "app_user_stage",
    "own_tournament_streams", "clips_synced", "streamer_verified",
    # Chat-Zähler (#2338): aus dem alten Block in die Registry gezogen
    "direct_messages_sent", "team_chat_messages_sent", "match_chat_messages_sent", "tournament_chat_messages_sent",
    # Katalog D (#615): Verein, Besonders, Geheim
    "member_since_founding_year", "pioneer_account", "distinct_game_wins_one_season", "all_visible_achievements",
    "witching_hour_matches", "lucky_seven_days", "palindrome_laps", "echo_results", "night_shift_nights", "full_moon_wins",
    "leap_day_logins", "member_documents_opened", "board_days", "profile_completed_fast", "membership_years",
    # Katalog D, Rest (#615): Zahlen aus der Vereinsakte - und die Stufe für „Überall dabei“ (#614)
    "meetings_attended", "member_votes_cast", "helper_shifts_completed", "helper_hours", "discord_servers_stage",
    # Katalog E (#678): Saison-Fundstücke
    "halloween_bats_scared", "season_collectibles_total",
    # Anmeldung (#1871): auch im alten Block, hier zusätzlich leicht für die Auswertung gleich nach der Anmeldung
    "tournaments_registered", "distinct_games_registered", "distinct_formats",
    # Katalog F (#1750): Abzeichen aus externen Wettbewerben
    "external_podiums", "external_seasons",
    # Eiserner Löwe (#2339): Monate in Folge mit einem gespielten Match
    "match_months_streak_max",
    # Katalog G (#2691): Rückmelder, Abgeholt, App-Serie, Push-Profi, Geehrt, Erste/r im Saal, Kalender-Stammgast, Rückblick
    "feedback_given", "prizes_picked_up", "app_streak_max", "push_topics_stage", "honours_received", "meetings_first_admitted",
    "calendar_feed_days", "year_reviews_opened",
    # Erfolge neu, Stufe 3 (#2741): Nachteule (geheim)
    "night_owl_matches",
    # Katalog H (#3018): Verirrt, aber flink (Löwen-Sprung)
    "loewen_sprung_days",
    # Katalog I (#1670): Vom Publikum gewählt (Live-Abstimmung am Event-Abend)
    "audience_votes_won",
)
CONDITION_KEY_STATUS.update({key: "live" for key in COUNTER_KEYS_V2})

# Katalog A (#612), B (#613), C (#614) und D (#615) ersetzen alte Gruppen: die abgelösten (REPLACED) und die neu
# definierten (REDEFINED) weichen aus dem Katalog, ihre Vergaben wandern beim Start über die Abbildung
# (services/achievement_migration.py).
_RETIRED = set(REPLACED) | set(REDEFINED) | set(REPLACED_B) | set(REDEFINED_B) | set(REPLACED_C) | set(REDEFINED_C) | set(REPLACED_D) | set(REDEFINED_D)
# Gleicher Code, neue Leiter: die alten Stufen-Codes dieser Gruppen (noch aus der alten Liste gelesen) - die Migration
# hebt Vergaben darauf auf die neuen Stufen und nimmt die alten Stufen aus der Datenbank (services/achievement_migration.py).
_REDEFINED_CODES = set(REDEFINED) | set(REDEFINED_B) | set(REDEFINED_C) | set(REDEFINED_D)
REDEFINED_OLD_TIERS: dict[str, list[str]] = {}
for _old in ACHIEVEMENT_TIERS:
    if _old["group_code"] in _REDEFINED_CODES:
        REDEFINED_OLD_TIERS.setdefault(_old["group_code"], []).append(_old["code"])
ACHIEVEMENT_GROUPS[:] = [g for g in ACHIEVEMENT_GROUPS if g["code"] not in _RETIRED] + GROUPS_A + GROUPS_B + GROUPS_C + GROUPS_D + GROUPS_E + GROUPS_F + GROUPS_G + GROUPS_H + GROUPS_I
ACHIEVEMENT_TIERS[:] = [t for t in ACHIEVEMENT_TIERS if t["group_code"] not in _RETIRED] + TIERS_A + TIERS_B + TIERS_C + TIERS_D + TIERS_E + TIERS_F + TIERS_G + TIERS_H + TIERS_I
# Weibliche Formen der Namen („Schneekönigin“) - welche eine Person sieht, entscheidet services/achievement_names.py.
apply_female_names(ACHIEVEMENT_GROUPS, ACHIEVEMENT_TIERS)
GROUP_MAPPING.update(REPLACED)
GROUP_MAPPING.update(REPLACED_B)
GROUP_MAPPING.update(REPLACED_C)
GROUP_MAPPING.update(REPLACED_D)

# Alte Kategorienamen in den Überschreibungen → neue (Streaming & Content → Creator, Fortschritt → Profil).
for _code, _category in list(CATEGORY_OVERRIDES.items()):
    CATEGORY_OVERRIDES[_code] = LEGACY_CATEGORY_MAP.get(_category, _category)


def apply_category_overrides(group: dict) -> dict:
    """Die Gruppe mit ihrer Kategorie v2 und dem Kennzeichen ``hidden`` - ohne das Original zu ändern."""
    override = CATEGORY_OVERRIDES.get(group.get("code"))
    out = {**group, "category": override} if override else dict(group)
    return annotate_group(out)


_GROUPS_BY_CODE = {g["code"]: g for g in ACHIEVEMENT_GROUPS}
for _tier in ACHIEVEMENT_TIERS:
    _tier.update(annotate_tier(_tier, _GROUPS_BY_CODE.get(_tier.get("group_code"))))

# Szenen der Blechplaketten (#2741, Teil B): je Negativ- und Fun-Stufe eine neutrale Kennung.
from .negative_scenes import NEGATIVE_SCENE_IDS, SECRET_NEGATIVE_GROUPS, apply_negative_scenes  # noqa: E402,F401

apply_negative_scenes(ACHIEVEMENT_TIERS)

GROUP_BY_CODE = {g["code"]: g for g in ACHIEVEMENT_GROUPS}
TIER_BY_CODE = {t["code"]: t for t in ACHIEVEMENT_TIERS}
