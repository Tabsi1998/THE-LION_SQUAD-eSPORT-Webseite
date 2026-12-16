"""Die Indizes aus der Vollprüfung (#930). mongomock merkt nicht, wenn ein Index fehlt - deshalb hält dieser Test die
Liste gegen eine Erwartung. Und: ein eindeutiger Index, der an alten Dubletten scheitert, darf den Start nicht
verhindern."""
import asyncio
import logging

import pytest
from mongomock_motor import AsyncMongoMockClient
from pymongo.errors import DuplicateKeyError

import database

# Was mindestens da sein muss: Sammlung -> Indexnamen (gewöhnliche tragen den Namen, den MongoDB selbst bildet).
EXPECTED = {
    "user_xp": {"user_unique"},
    "ceremony_seen": {"user_unique"},  # Zeremonie einmal je Konto (#2450)
    "user_achievement_stats": {"user_unique"},
    "user_signals": {"user_name_unique"},
    "news_reads": {"user_news_unique"},
    "discord_memberships": {"user_guild_unique"},
    "discord_rank_ups": {"key_unique"},  # Aufstiegs-Meldung einmal je Person, Prestige und Rang (#2238)
    "youtube_videos": {"channel_video_unique"},
    "platform_links": {"platform_external_unique", "user_platform_unique", "user_id_1"},
    "moderation_sanctions": {"user_id_1_status_1", "erase_after_1"},
    "moderation_strikes": {"user_id_1", "source_1_ref_id_1", "erase_after_1"},
    # Frist nach der Kontolöschung (#1029)
    "consent_records": {"erase_after_1"},
    "consent_decisions": {"erase_after_1", "open_decision_unique"},
    "match_reports_v2": {"erase_after_1"},
    "contact_messages": {"erase_after_1"},
    "user_reports": {"erase_after_1"},
    "team_members": {"team_id_1_user_id_1", "user_id_1"},
    "membership_applications": {"user_id_1_status_1", "status_1"},
    "media_scans": {"state_1", "owner_id_1"},
    "billing_cases": {"order_id_1_status_1", "status_1"},
    "billing_orders": {"booking_key_unique"},
    # Mail-Warteschlange (#2067): je Schlüssel gegen doppelten Versand höchstens eine Mail; Mails ohne Schlüssel frei.
    "mail_jobs": {"dedupe_key_unique"},
    "tournament_awards": {"tournament_id_1_registration_id_1", "registration_id_1"},
    # Saisonende-Moment (#1639): je Season und Co-Team einer; gesehen, Abgleich, Hinweis an Profil und Teamseite.
    "league_moments": {"season_entrant_unique", "audience_ids_1", "season_id_1", "player_ids_1", "team_id_1"},
    "team_squads": {"team_id_1"},
    "chat_attachments": {"owner_id_1", "status_1_created_at_1"},
    "match_proof_photos": {"id_unique", "match_id_1"},
    "stream_watches": {"user_id_1_day_1_key_1"},
    "match_commendations": {"match_id_1_from_registration_id_1", "to_registration_id_1", "from_user_id_1"},
    "club_member_profiles": {"user_id_1", "dolibarr_member_id_1"},
    "news_posts": {"published_1_published_at_-1"},
    "seasons": {"status_1"},
    "tournaments": {"start_date_1"},
    "events": {"start_date_1"},
    "f1_challenges": {"start_date_1"},
    "discord_activity": {"user_day_unique"},
    "discord_guild_stats": {"guild_day_unique"},
    "discord_guild_active": {"guild_day_user_unique", "user_id_1", "day_1"},
    # Fast Lap (#1584): ein Gewinn je Platz und Person, eine Punktezeile je Saison, Strecke und Person.
    "prize_pickups": {"fastlap_place_user_unique"},
    "season_points": {"fastlap_source_user_unique", "source_id_1_source_type_1"},  # #2123: je Turnier
    # Vereins-T-Shirt beim Erstbeitritt (#2963): ein Eintrag je Konto und je Mitglied.
    "club_shirts": {"club_shirt_user_unique", "club_shirt_member_unique", "id_1", "status_1_updated_at_1"},
    # Shop (#1703): Idempotenz je Bestellung und Printful-Auftrag, einmalige Ereignisse, eindeutiger Katalog.
    "shop_orders": {"idempotency_key_unique", "printful_external_id_unique", "id_1", "user_id_1", "status_1_created_at_-1"},
    "shop_order_items": {"order_position_unique", "user_id_1"},
    "shop_order_events": {"order_event_unique", "order_id_1_at_1"},
    "shop_products": {"slug_unique", "id_1"},
    "shop_variants": {"sku_unique", "id_1", "product_id_1"},
    "shop_product_versions": {"product_id_1_replaced_at_-1"},
    "shop_designs": {"design_version_unique", "public_id_unique"},
    "shop_design_profiles": {"design_key_unique"},
    "shop_gamertag_files": {"test_sha256_unique", "public_id_unique", "user_id_1"},
    "shop_design_colors": {"placement_color_unique"},
    "shop_print_templates": {"printful_product_unique"},
    "shop_print_files": {"public_id_unique", "base_version_unique", "user_id_1", "order_id_1"},
    "shop_printful_variants": {"provider_variant_unique"},
    "shop_carts": {"user_unique"},
    # Printful-Adapter (#1705): Claims vor dem Anlegen und Bestätigen.
    "shop_printful_drafts": {"external_id_unique"},
    "shop_printful_confirmations": {"order_unique", "idempotency_key_unique"},
    # Testentwürfe an Printful (#2062): je Kennung und je external_id ein Protokoll.
    "shop_test_drafts": {"id_unique", "external_id_unique"},
    # Mockups (#1710): je Produkt und Farbe ein offener Auftrag, Warteschlange und Bilder je Produkt.
    "shop_mockup_jobs": {"active_key_unique", "state_1_next_attempt_at_1", "product_id_1"},
    "shop_product_images": {"product_id_1_superseded_at_1"},
    # Gamertag-Mockups der Kasse (#1710): Warteschlange, je Käufer und Schlüssel, je Bestellung
    "shop_buyer_mockups": {"state_1_next_attempt_at_1", "user_id_1_key_1_created_at_-1", "order_id_1"},
    # Erfolge (#2338): Chat-Zähler je Person und Tag, besuchte Events je Person.
    "team_chat_messages": {"user_id_1_created_at_1"},
    "match_chat_messages": {"user_id_1_created_at_1"},
    "tournament_chat_messages": {"user_id_1_created_at_1"},
    "event_registrations": {"user_id_1"},
    # Kapitän im Altbestand (#2338): letzte Übergabe je Team, neueste zuerst.
    # Protokoll der Season im Leitstand (E.4, #2209).
    "audit_logs": {"action_1_target_id_1_created_at_-1", "target_id_1_created_at_-1", "data.season_id_1_created_at_-1"},
    # Liga-Erinnerungen (#1647): je Person und Schlüssel eine Nachricht, nur Zeilen mit Schlüssel.
    "notifications": {"user_unique_dedupe_unique"},
}


def fresh():
    return AsyncMongoMockClient()["indizes"]


async def names(db, collection: str) -> set[str]:
    return set(await getattr(db, collection).index_information())


def test_every_index_of_the_audit_exists_and_the_list_has_no_strays():
    async def scenario():
        db = fresh()
        summary = await database.init_audit_indexes(db)
        assert summary == {"unique": len(database.AUDIT_UNIQUE_INDEXES), "blocked": [], "plain": len(database.AUDIT_INDEXES)}
        for collection, wanted in EXPECTED.items():
            assert wanted <= await names(db, collection), collection
        listed = {row[0] for row in database.AUDIT_UNIQUE_INDEXES} | {row[0] for row in database.AUDIT_INDEXES}
        assert listed == set(EXPECTED), "neuer Index? Dann gehört er auch in die Erwartung dieses Tests"
    asyncio.run(scenario())


def test_the_unique_indexes_really_refuse_a_second_row():
    async def scenario():
        db = fresh()
        await database.init_audit_indexes(db)
        await db.user_xp.insert_one({"user_id": "u1", "total": 10})
        with pytest.raises(DuplicateKeyError):
            await db.user_xp.insert_one({"user_id": "u1", "total": 5})
        await db.platform_links.insert_one({"platform": "discord", "external_id": "42", "user_id": "u1"})
        with pytest.raises(DuplicateKeyError):
            await db.platform_links.insert_one({"platform": "discord", "external_id": "42", "user_id": "u2"})
        # Dieselbe Kennung auf einer anderen Plattform und Verknüpfungen ohne Kennung stören einander nicht.
        await db.platform_links.insert_one({"platform": "twitch", "external_id": "42", "user_id": "u2"})
        await db.platform_links.insert_one({"platform": "steam", "user_id": "u1"})
        await db.platform_links.insert_one({"platform": "steam", "user_id": "u2"})
        # Je Person und Plattform eine Verknüpfung (#1027).
        with pytest.raises(DuplicateKeyError):
            await db.platform_links.insert_one({"platform": "discord", "external_id": "43", "user_id": "u1"})
    asyncio.run(scenario())


def test_doubled_platform_links_are_merged_before_the_unique_index(caplog):
    """#1027: Ältere Dubletten (eine Person, eine Plattform, zwei Zeilen) halten den eindeutigen Index nicht auf -
    die zuletzt verknüpfte Zeile bleibt, die anderen gehen, andere Personen und Plattformen bleiben unberührt."""
    async def scenario():
        db = fresh()
        await db.platform_links.insert_many([
            {"id": "alt", "platform": "discord", "external_id": "1", "user_id": "u1", "linked_at": "2026-01-01T00:00:00+00:00"},
            {"id": "neu", "platform": "discord", "external_id": "2", "user_id": "u1", "linked_at": "2026-05-01T00:00:00+00:00"},
            {"id": "twitch", "platform": "twitch", "external_id": "3", "user_id": "u1", "linked_at": "2026-02-01T00:00:00+00:00"},
            {"id": "andere", "platform": "discord", "external_id": "4", "user_id": "u2", "linked_at": "2026-01-01T00:00:00+00:00"},
        ])
        with caplog.at_level(logging.WARNING, logger="database"):
            summary = await database.init_audit_indexes(db)
        assert summary["blocked"] == []
        assert "user_platform_unique" in await names(db, "platform_links")
        assert sorted(row["id"] for row in await db.platform_links.find({}, {"_id": 0, "id": 1}).to_list(10)) == ["andere", "neu", "twitch"]
        assert any("zusammengeführt" in record.getMessage() for record in caplog.records)
        # Ein weiterer Start findet nichts mehr zu tun.
        assert await database.merge_duplicate_platform_links(db) == 0
    asyncio.run(scenario())


def test_old_duplicates_do_not_stop_the_start_and_the_unique_index_follows_once_they_are_gone(caplog):
    async def scenario():
        db = fresh()
        await db.user_xp.insert_one({"user_id": "u1", "total": 10})
        await db.user_xp.insert_one({"user_id": "u1", "total": 5})
        with caplog.at_level(logging.WARNING, logger="database"):
            summary = await database.init_audit_indexes(db)
        assert summary["blocked"] == ["user_xp.user"] and summary["unique"] == len(database.AUDIT_UNIQUE_INDEXES) - 1
        assert "user_plain" in await names(db, "user_xp") and "user_unique" not in await names(db, "user_xp")
        assert any("user_xp" in record.getMessage() and "Dubletten" in record.getMessage() for record in caplog.records)
        # Ein zweiter Start mit denselben Dubletten ändert nichts und scheitert nicht.
        assert (await database.init_audit_indexes(db))["blocked"] == ["user_xp.user"]

        await db.user_xp.delete_one({"total": 5})
        assert (await database.init_audit_indexes(db))["blocked"] == []
        found = await names(db, "user_xp")
        assert "user_unique" in found and "user_plain" not in found, "der gewöhnliche Index macht dem eindeutigen Platz"
        assert (await database.init_audit_indexes(db))["unique"] == len(database.AUDIT_UNIQUE_INDEXES), "ein weiterer Start lässt alles stehen"
    asyncio.run(scenario())


def test_the_whole_index_setup_calls_the_audit_block():
    async def scenario(monkeypatch_db):
        await database.init_indexes()
        assert "user_unique" in await names(monkeypatch_db, "user_xp")
        assert "user_id_1_status_1" in await names(monkeypatch_db, "moderation_sanctions")
    db = fresh()
    original = database.get_db
    database.get_db = lambda: db
    try:
        asyncio.run(scenario(db))
    finally:
        database.get_db = original


def test_the_heat_rebuild_queue_fields_are_indexed():
    """#2033: der Minuten-Job liest fällige Auswertungen (``next_at``) und wartende „überfüllt“-Vermerke (reihum nach
    ``checked_at``) sortiert - beides mit Index, nur auf Turnieren, die so ein Feld tragen."""
    async def scenario(index_db):
        await database.init_indexes()
        found = await names(index_db, "tournaments")
        assert "heat_rebuild_pending.next_at_1" in found
        assert "heat_rebuild_incomplete.reason_1_heat_rebuild_incomplete.checked_at_1" in found
    db = fresh()
    original = database.get_db
    database.get_db = lambda: db
    try:
        asyncio.run(scenario(db))
    finally:
        database.get_db = original
