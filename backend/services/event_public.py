"""Ein Event, wie es öffentliche Antworten zeigen (#2127): ohne die Felder, die nur die Verwaltung braucht.

Website, App, Startseite und das Event am Turnier bekommen dieselbe Fassung. Bleibt die Preisangabe (``offer``), die das
Anmeldeformular braucht; die Abrechnung selbst (``billing``) sieht nur, wer Finanzen hat. Die Turnierleitung bekommt in
ihren eigenen Ansichten weiter alle Felder (``keep_internal``).
"""
from __future__ import annotations

from services import event_entry, pricing

INTERNAL_EVENT_FIELDS = frozenset({
    "created_by", "updated_by",
    "newsletter_sent_at", "newsletter_sent_count", "newsletter_sent_by", "newsletter_skipped_reason", "newsletter_checked_at",
    "discord_checked_at", "discord_outcome", "discord_skip",
    "discord_scheduled_event", "discord_scheduled_guilds", "discord_scheduled_days", "discord_scheduled_day_guilds",
    "members_notified_at", "members_notified_count",
    "slug_history", "cancel_round",
    # Plan A/B/C (#2613): der Zähler der Umschaltungen dient nur dem Server (Nachricht je Umschaltung, Gleichzeitigkeit).
    "place_plan_round", "place_plan_used_keys",
    # Standorte mit Plänen (#2636): Zähler der Zustandsänderungen und die geplante Zeit, solange abgeleitet ist.
    "site_round", "planned_times", "site_notices",
    # Mindestanzahl (#2614): wann die Turnierleitung den Hinweis „zu wenige“ bekam.
    "min_registrations_notice",
    # Unter-Events (#2663): die Kennung des Haupt-Events nicht nach außen - sonst verriete ein öffentliches Unter-Event
    # ein internes Haupt-Event. Die Event-Seite zeigt statt dessen ``parent_event``, wenn die Person es sehen darf.
    "parent_event_id",
})


def public_event(event: dict, *, keep_internal: bool = False, finance: bool = False) -> dict:
    """Eine neue Fassung des Events für die Antwort; das übergebene Dokument bleibt, wie es ist."""
    source = event or {}
    out = dict(source) if keep_internal else {key: value for key, value in source.items() if key not in INTERNAL_EVENT_FIELDS}
    if not keep_internal and isinstance(out.get("min_registrations"), dict) and out["min_registrations"].get("public") is False:
        # Mindestanzahl nur für die Verwaltung (#2614): weder Einstellung noch Stand.
        out.pop("min_registrations", None)
        out.pop("minimum", None)
    # Eintritt beim fremden Veranstalter (#1689): Altdaten ohne Angabe heißen „noch nicht bekannt“, eigene Events haben
    # das Feld nicht - dort gilt die Abrechnung.
    entry = event_entry.entry_view(out)
    if entry:
        out["external_entry"] = entry
    else:
        out.pop("external_entry", None)
    if "billing" in out:
        out.setdefault("offer", pricing.public_offer(out.get("billing")))
        if not finance:
            del out["billing"]
    return out


# Turniere und Fast Laps auf der Startseite und an der Event-Seite: Web und App lesen dort Titel, Termine, Status, Spielart
# und Plätze. Der Stand der Hintergrund-Jobs (Discord, Newsletter, Meldungen, Umplanen) und die Abrechnung gehören nicht dazu;
# das Startgeld zeigen die Turnierseite und „Spielst du auch mit?“ über ihre eigenen Wege. Den Link zum Discord-Server eines
# Turniers liest die Turnierseite - er bleibt.
INTERNAL_COMPETITION_FIELDS = frozenset({"billing", "created_by", "updated_by", "creation_key", "locked_by", "slug_history", "participant_removal_plan"})
INTERNAL_COMPETITION_PREFIXES = ("discord_", "newsletter_", "members_notified_", "heat_rebuild_")
PUBLIC_DISCORD_FIELDS = frozenset({"discord_link"})


def _internal_competition_field(key: str) -> bool:
    if key in PUBLIC_DISCORD_FIELDS:
        return False
    return key in INTERNAL_COMPETITION_FIELDS or key.startswith(INTERNAL_COMPETITION_PREFIXES)


def public_competition(doc: dict) -> dict:
    """Ein Turnier oder eine Fast Lap für diese öffentlichen Wege; das übergebene Dokument bleibt, wie es ist."""
    return {key: value for key, value in (doc or {}).items() if not _internal_competition_field(key)}


# Turnier- und Fast-Lap-Seiten für Personen ohne Leitungsrechte (#2185): eine Liste erlaubter Felder statt einer Sperrliste,
# damit ein neues internes Feld nicht von selbst hinausgeht. Was hier steht, lesen Web (Turnierseite, Karten, Baum, Tabelle,
# TV-Ansicht), App und Druck - per grep geprüft. Ein neues öffentliches Feld kommt hier dazu, sonst fehlt es Gästen.
# Was die Leitung und die Helfer des Turniers brauchen, bekommen sie weiter vollständig.
_SHARED_PUBLIC_FIELDS = frozenset({
    # Kennung, Titel, Beschreibung, Bild
    "id", "slug", "title", "description", "banner_url", "game_id", "game", "event_id", "event", "partners",
    # Stand und Termine
    "status", "public_phase", "visibility", "is_public", "start_date", "end_date", "created_at", "updated_at",
    "started_at", "completed_at", "results_published_at", "cancelled_at", "cancel_reason",
    # Anmeldung
    "registration_enabled", "online_registration_enabled", "registration_open_from", "registration_open_until",
    "participant_count", "max_participants", "offer",
    # Plattform, Preise, Stream
    "platform", "platforms", "prize_pool", "prize_places", "location",
    "has_live_stream", "stream_platform", "stream_url", "stream_title", "stream_link", "twitch_channel", "twitch_enabled", "show_chat",
    # Versionen der Turnier-Engine: Web und App wählen danach die Darstellung.
    "engine_version", "ruleset_version", "version_inferred",
    # Zugangslink, mit dem die Person gerade schaut.
    "access_link",
})

PUBLIC_TOURNAMENT_FIELDS = _SHARED_PUBLIC_FIELDS | frozenset({
    # Format und Regeln
    "format", "format_label", "team_mode", "team_size", "substitutes_allowed", "min_participants", "best_of", "bronze_match",
    "grand_final_mode", "seeding_mode", "advancement_mode", "randomize_advancement_rounds", "draw_show_minutes",
    "swiss_settings", "table_tiebreakers", "game_mode", "rules", "scoring_rules", "checkin_rules", "schedule_rules", "veto_rules",
    "award_images", "round_sponsors",
    # Ablauf: vor Ort oder online, Termine der Spiele, Fristen
    "event_mode", "is_hybrid", "result_entry_mode", "schedule_mode", "matchday_days", "default_match_weekday", "default_match_time",
    "match_schedule_response_hours", "match_duration_minutes", "match_buffer_minutes", "match_break_minutes", "auto_start_enabled",
    "no_show_minutes_on_site", "no_show_minutes_online", "result_confirm_minutes_online", "result_confirm_hours_league",
    "check_in_from", "check_in_until", "check_in_closed_at", "self_checkin", "show_participants",
    # Anmeldung
    "is_invite_only", "block_club_member_registration", "requires_event_registration", "event_gate", "waitlist_count",
    "onsite_registration",
    # Turnierbaum, Phasen, Liga - in einer Staffel auch die Spielregeln der Liga, die Spielseite und Meldeformular lesen
    "has_bracket_tree", "stages", "league_context", "league_label", "league_links", "final_table",
    "lineup_mode", "lineup_min_players", "lineup_amend_hours", "min_squad_size", "scores_required", "result_rules", "map_repeat",
    "game_mode_order", "round_robin_legs", "blocked_periods",
    # Discord-Server des Turniers (der Link, nicht der Stand der Discord-Jobs)
    "discord_link",
    # Was die Person hier darf (#1353) - für Gäste alles „nein“; Web und App blenden danach Knöpfe aus.
    "can_manage_results", "can_manage_all_results", "can_plan_matches", "can_manage_structure", "can_check_in",
    "can_manage_participants", "can_assign_stations", "can_use_staff_tools", "staff_scopes",
    "league_capabilities", "can_edit_staffel",
    # Fast Laps desselben Events
    "related_f1_challenges",
})

PUBLIC_CHALLENGE_FIELDS = _SHARED_PUBLIC_FIELDS | frozenset({
    # Fahrzeug, Wetter, Hilfen, Versuche
    "vehicle", "weather", "assists_allowed", "controller_type", "max_attempts", "unlimited_attempts", "attempt_limit",
    # Wertung und Vereinsreferenzen
    "is_championship", "points_per_position", "block_club_member_results", "allow_club_reference_times", "show_club_reference_times",
    "club_reference_policy", "club_reference_count",
    # Strecken und Zahlen
    "tracks", "track_count", "can_manage_times",
})


def _allowed(doc: dict, fields: frozenset) -> dict:
    return {key: value for key, value in (doc or {}).items() if key in fields and not _internal_competition_field(key)}


def public_tournament(doc: dict) -> dict:
    """Ein Turnier für Gäste und Mitglieder ohne Rechte daran (#2185); das übergebene Dokument bleibt, wie es ist."""
    return _allowed(doc, PUBLIC_TOURNAMENT_FIELDS)


def public_challenge(doc: dict) -> dict:
    """Eine Fast Lap für Gäste und Mitglieder ohne Rechte daran (#2185); das übergebene Dokument bleibt, wie es ist."""
    return _allowed(doc, PUBLIC_CHALLENGE_FIELDS)
