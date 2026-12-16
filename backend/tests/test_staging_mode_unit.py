"""Staging (#1684): kein Versand nach außen, keine Suchmaschinen, keine Personendaten."""
import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import staging_anonymize as anon  # noqa: E402
from services.outbound_guard import outbound_disabled, staging_mode  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_staging_mode_locks_outbound(monkeypatch):
    monkeypatch.delenv("OUTBOUND_DISABLED", raising=False)
    monkeypatch.setenv("STAGING_MODE", "true")
    assert staging_mode() and outbound_disabled()
    monkeypatch.delenv("STAGING_MODE")
    assert not staging_mode() and not outbound_disabled()


def test_send_mail_sends_nothing_in_staging(monkeypatch):
    import email_service

    monkeypatch.setenv("STAGING_MODE", "true")
    logs = []

    class Logs:
        async def insert_one(self, doc):
            logs.append(doc)

    class Db:
        email_logs = Logs()

    async def cfg():
        return {"enabled": True, "api_key": "k", "from_header": "a <a@b.c>"}

    monkeypatch.setattr(email_service, "get_db", lambda: Db())
    monkeypatch.setattr(email_service, "_get_email_config", cfg)
    monkeypatch.setattr(email_service.resend.Emails, "send", lambda *a, **k: pytest.fail("Mail ging raus"))
    result = asyncio.run(email_service.send_mail("x@example.org", "Betreff", "<p>Hallo</p>"))
    assert result == {"ok": False, "reason": "outbound_disabled"}
    assert logs[0]["status"] == "skipped"


def test_queue_dispatch_is_locked(monkeypatch):
    from services import mail_queue

    monkeypatch.setenv("STAGING_MODE", "true")
    with pytest.raises(RuntimeError, match="gesperrt"):
        asyncio.run(mail_queue._dispatch({"provider": "smtp", "smtp_host": "h"}, "x@example.org", "s", "<p>h</p>"))


def test_robots_blocks_everything_in_staging(monkeypatch):
    from routes import phase_fg_routes

    monkeypatch.setenv("STAGING_MODE", "true")
    response = asyncio.run(phase_fg_routes.robots())
    assert response.body.decode() == "User-agent: *\nDisallow: /\n"
    assert response.headers["x-robots-tag"] == "noindex, nofollow"


def test_anonymizer_refuses_outside_staging():
    ok = {"STAGING_MODE": "true", "DB_NAME": "tls_arena_staging", "STAGING_TEST_PASSWORD": "x" * 12}
    assert anon.guard(ok) == "x" * 12
    with pytest.raises(SystemExit):
        anon.guard({**ok, "STAGING_MODE": ""})
    with pytest.raises(SystemExit):
        anon.guard({**ok, "DB_NAME": "tls_arena"})
    with pytest.raises(SystemExit):
        anon.guard({**ok, "STAGING_TEST_PASSWORD": "kurz"})


def test_user_update_replaces_identity_and_sets_the_password():
    update = anon.anonymized_user_update(7, {"password_hash": "h"})["$set"]
    assert update["email"] == "test7@staging.invalid" and update["password_hash"] == "h"
    assert "role" not in update


def test_personal_fields_are_dropped_by_pipeline_with_the_private_ones():
    cond = anon.personal_fields_pipeline()[0]["$replaceWith"]["$arrayToObject"]["$filter"]["cond"]["$and"]
    dropped = cond[0]["$not"][0]["$in"][1]
    assert "first_name" in dropped and "steam_id" in dropped and "mfa_secret" in dropped
    assert "_handle$" in cond[1]["$not"][0]["$regexMatch"]["regex"]


def test_settings_secrets_are_blanked_nested():
    doc = {"_id": 1, "id": "email", "resend_api_key": "enc", "smtp": {"smtp_password": "p", "smtp_host": "h"}, "club_name": "X"}
    cleaned = anon.blanked_settings(doc)
    assert cleaned == {"id": "email", "resend_api_key": "", "smtp": {"smtp_password": "", "smtp_host": "h"}, "club_name": "X"}


def test_staging_compose_sets_the_lock():
    text = (ROOT / "docker-compose.staging.yml").read_text(encoding="utf-8")
    assert 'STAGING_MODE: "true"' in text and 'DISABLE_SCHEDULER: "${DISABLE_SCHEDULER:-true}"' in text


def test_every_personal_collection_is_wiped_or_replaced():
    from services.personal_data import PERSONAL

    covered = set(anon.WIPED_COLLECTIONS) | set(anon.REPLACED_NOT_WIPED)
    assert set(PERSONAL) <= covered, f"nicht anonymisiert: {sorted(set(PERSONAL) - covered)}"
    assert len(anon.WIPED_COLLECTIONS) >= 100


def test_settings_secrets_in_lists_and_pass_keys_are_blanked():
    doc = {"id": "email", "smtp_pass": "x", "dpop_key": "pem", "list": [{"api_key": "k", "host": "h"}]}
    assert anon.blanked_settings(doc) == {"id": "email", "smtp_pass": "", "dpop_key": "", "list": [{"api_key": "", "host": "h"}]}


def test_dolibarr_is_forced_off_and_game_server_secret_blanked():
    cleaned = anon.blanked_settings({"id": "dolibarr", "mode": "live", "write_enabled": True, "base_url": "u"})
    assert cleaned["mode"] == "off" and cleaned["write_enabled"] is False
    assert "access_secret" in anon.BLANKED_FIELDS["game_servers"]
