"""Erfolge neu, Stufe 3, Teil B (#2741): eine neutrale Szenen-Kennung je Negativ- und Fun-Stufe.

Jede der 50 Stufen bekommt auf der Blechplakette ihre eigene kleine Szene und ihre eigene Antipp-Animation (Fabian,
02.12.2026). Anders als bei Geheim und Legendär hängt die Kennung an der **Stufe**, nicht an der Gruppe: eine Gruppe wie
„Anwesenheits-Mängel“ hat vier ganz verschiedene Missgeschicke.

Das Web lädt die Szene über diese Kennung (frontend/src/components/achievements/scenes/sets/<scene_id>.jsx); sie verrät
weder Code noch Namen. Ausgeliefert wird sie mit der Stufe selbst: Eine vergebene Plakette ist - wie bisher jede vergebene
Negativ-Stufe - für alle sichtbar, die das Profil sehen dürfen, auch auf fremden Profilen samt Szene (Fabian, 02.12.2026).
Vor der Vergabe schickt der Server eine Negativ-Stufe nirgends mit, außer in der Verwaltung. Für die geheimen Fun-Awards und
Patzer gilt damit dieselbe Regel wie für die geheimen Erfolge: keine Kennung vor dem Fund.
Wächter: tests/test_achievement_scenes_flow.py.
"""

NEGATIVE_SCENE_IDS: dict[str, str] = {
    # Anwesenheits-Mängel
    "neg_afk": "s9eb2fd", "neg_no_show": "s2c717c", "neg_late_checkin": "s1cf8b9", "neg_ghost": "se1a7b7",
    # Fairplay-Verstöße
    "neg_dispute": "s4d8aaa", "neg_dispute_loop": "sa186ae", "neg_chat_warning": "sdf0cf8", "neg_rage_quit": "sde2893",
    "neg_controller_throw": "s5d01d6",
    # Fast-Lap-Pannen
    "neg_invalid_lap": "s058b41", "neg_dnf": "s03ddef", "neg_offroad": "s366fd8", "neg_reverse": "s7b5126",
    "neg_slowest": "s8f66fd", "neg_ghost_lap": "s92e0eb",
    # Team-Probleme
    "neg_team_no_show": "sd20547", "neg_team_friendly_fire": "sa8f7bd", "neg_team_late": "se3f55f", "neg_team_revolving": "s8d1a73",
    # Sonstige Mängel
    "neg_holzmedaille": "s3f9815", "neg_nullachter": "s8bc71d", "neg_tilt_master": "s57a0fb", "neg_warmup_master": "se18b45",
    "neg_snack_break": "se5b7e8",
    # Geheime Fun-Awards
    "neg_wrong_lobby": "s53d035", "neg_mute_master": "s5f343f", "neg_screenshot_missing": "sce9b5d", "neg_patchday_victim": "s0cbe8d",
    "neg_cable_chaos": "sa5a606", "neg_alt_tab_champion": "sfcda90", "neg_rulebook_speedrun": "s5a2546", "neg_start_sleep": "s14f792",
    "neg_setup_curse": "s1b34f6", "neg_capslock_captain": "se108d3",
    # Geheime Patzer
    "neg_stream_muted": "s47ff78", "neg_wrong_game": "s7ff3f7", "neg_bracket_blind": "sf27f6d", "neg_ping_panic": "sb4b358",
    "neg_keyboard_gymnastics": "sc643e5", "neg_controller_lowbat": "s225b5b", "neg_last_second_update": "sb7d4c3",
    "neg_rule_question_loop": "sa621b2", "neg_wrong_car": "s2a4765", "neg_boxenfunk_chaos": "sf893df",
    "neg_photo_finish_fail": "s3669ef", "neg_lobby_tourist": "sacf0a8", "neg_capslock_strategy": "s2d7fb8", "neg_snack_meta": "s3fb81d",
    "neg_warmup_worldchamp": "s8660c6", "neg_setup_jenga": "s41e251",
}

# Die geheimen Negativ-Gruppen: ihre Codes und Namen stehen nie im ausgelieferten Web (scripts/check-secret-bundle.mjs).
SECRET_NEGATIVE_GROUPS = ("neg_fun", "neg_secret_fun")


def apply_negative_scenes(tiers: list[dict]) -> None:
    """Die Kennung an jede Negativ- und Fun-Stufe schreiben (beim Laden des Katalogs, der Seed trägt sie in die Datenbank)."""
    for tier in tiers:
        scene_id = NEGATIVE_SCENE_IDS.get(tier.get("code"))
        if scene_id:
            tier["scene_id"] = scene_id
