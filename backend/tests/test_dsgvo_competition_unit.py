import asyncio

from routes import dsgvo_routes


class FakeCursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, *_args):
        return self

    def limit(self, _count):
        return self

    async def to_list(self, limit):
        return self.rows[:limit]


class FakeCollection:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def find(self, query=None, _projection=None):
        if query and "user_id" in query:
            rows = [row for row in self.rows if row.get("user_id") == query["user_id"]]
        elif query and "to" in query:
            rows = [row for row in self.rows if row.get("to") == query["to"]]
        elif query and "member_ids" in query:
            rows = [row for row in self.rows if query["member_ids"] in (row.get("member_ids") or [])]
        else:
            rows = self.rows
        return FakeCursor(rows)

    async def find_one(self, query, _projection=None):
        return next((row for row in self.rows if row.get("id") == query.get("id")), None)


class FakeDb:
    def __init__(self):
        self.users = FakeCollection([{"id": "u1", "email": "lion@example.at", "display_name": "Lion"}])
        self.tournaments = FakeCollection()
        self.tournament_registrations = FakeCollection([{
            "id": "r1",
            "tournament_id": "t1",
            "user_id": "u1",
            "display_name": "Lion",
        }])
        self.matches = FakeCollection([{
            "id": "legacy-1",
            "tournament_id": "t1",
            "participant_a_id": "r1",
            "participant_b_id": "r2",
            "winner_id": "r1",
            "loser_id": "r2",
            "status": "completed",
        }])
        self.matches_v2 = FakeCollection([{
            "id": "stage-1",
            "tournament_id": "t1",
            "stage_id": "s1",
            "slots": [{"slot": 1, "registration_id": "r1", "status": "filled"}],
            "results": [{"registration_id": "r1", "rank": 1}],
            "advancement": [],
            "status": "completed",
        }])
        self.f1_lap_times = FakeCollection()
        self.teams = FakeCollection()
        self.email_logs = FakeCollection([{"id": "mail-1", "to": "lion@example.at"}])
        for name in (
            "consent_records", "memberships", "user_socials", "event_registrations", "event_poll_votes", "event_tally_marks", "event_tally_payments", "team_members",
            "team_invites", "user_achievements", "season_points", "prize_pickups", "notifications", "mail_digest_items",
            "direct_messages", "friendships", "user_blocks", "user_reports", "mobile_push_tokens", "web_push_subscriptions", "discord_guild_active",
            "mobile_client_logs", "audit_logs", "event_messages", "platform_links", "user_signals", "news_reads", "stream_watches",
            "user_achievement_stats", "match_commendations", "advent_openings", "season_raffle_entries",
            "easter_finds", "easter_progress",
            # Zeremonie einmal je Konto (#2450)
            "ceremony_seen",
            # Auskunft Fassung 3 (#928)
            "user_xp", "xp_events", "club_member_profiles", "membership_applications", "membership_invitations",
            "board_positions", "tournament_staff_assignments", "league_staff", "moderation_items", "discord_activity",
            "discord_memberships", "media_uploads",
            # Auskunft Fassung 4: Einlass bei der Generalversammlung
            "meeting_admissions",
            # Eingesandte Galerie-Fotos (#1186)
            "gallery_submissions",
            # Auskunft Fassung 5 (#1030): alles aus services/personal_data.py
            "auth_sessions", "passkeys", "access_links", "consent_decisions", "chat_reads", "document_opens", "year_review_notices",
            "feedback_receipts", "dissolved_teams", "team_chat_messages", "match_chat_messages", "tournament_chat_messages", "chat_attachments",
            "moderation_strikes", "moderation_sanctions", "discord_moderation_log", "competition_sanctions", "contact_messages", "discord_tickets", "achievement_events", "user_stickers",
            "twitch_stream_sessions", "tournament_stream_announcements", "dolibarr_links", "dolibarr_identities",
            "dolibarr_honours", "billing_orders", "billing_customers", "match_reports_v2", "match_schedule_proposals",
            "match_proof_photos", "f1_staff_assignments", "season_standings", "season_rank_snapshots", "upload_events",
            # Externe Serien (#1741): Captain, Teilnahmen und Aliase über eigene Vereinsprofile
            "reference_series_staff", "reference_participants", "reference_aliases",
            # Wunschnummer (#2034)
            "jersey_numbers", "jersey_number_requests",
            # Liga-Kader mit Spiel-ID je Season (#2108)
            "league_rosters", "league_transfers", "league_appearances", "league_rule_consents", "league_applications",
            # Season abgesagt bzw. Absage zurückgenommen (#2745): die eigenen Schritte als Leitung
            "league_seasons",
            # Shop (#1703)
            "shop_orders", "shop_order_items", "shop_carts", "club_shirts", "shop_gamertag_files", "shop_print_files",
            # Gamertag-Mockups der Kasse (#1710)
            "shop_buyer_mockups",
            # Dienstplan (#2635), Stufe 2 mit den Änderungswünschen, Schicht-Wünsche (#2718)
            "duty_shifts", "duty_rosters", "duty_requests", "duty_shift_wishes",
            # Live-Abstimmung (#1670): die Person hinter einer Antwort
            "event_polls",
        ):
            setattr(self, name, FakeCollection())


def test_dsgvo_export_includes_canonical_stage_match_references(monkeypatch):
    payload = asyncio.run(dsgvo_routes._user_data_export(FakeDb(), "u1"))

    assert payload["user"]["id"] == "u1"
    assert [registration["id"] for registration in payload["tournament_registrations"]] == ["r1"]
    assert {match["source"]["engine"] for match in payload["competition_matches"]} == {"stage"}
    assert payload["email_logs"][0]["id"] == "mail-1"
