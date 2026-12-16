"""Erreichbarkeits-Wächter (#3058): Prüfpunkte und Compose-Datei sind stimmig, nichts Geheimes steht im Repository."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SYNC = ROOT / "scripts" / "uptime-kuma-sync.py"
CONFIG = ROOT / "deploy" / "uptime-kuma" / "monitors.json"


@pytest.fixture(scope="module")
def sync():
    spec = importlib.util.spec_from_file_location("uptime_kuma_sync", SYNC)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_shipped_config_loads_and_names_are_unique(sync):
    config = sync.load_config(CONFIG)
    assert len(config["monitors"]) >= 5
    assert any(m["url"].endswith("/api/health/ready") for m in config["monitors"] if m["type"] == "http")


def test_the_discord_address_is_only_named_never_stored():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["notification"]["webhook_env"] == "KUMA_DISCORD_WEBHOOK_URL"
    assert "discord.com/api/webhooks" not in CONFIG.read_text(encoding="utf-8")


def test_a_check_without_https_is_refused(sync, tmp_path):
    bad = tmp_path / "m.json"
    bad.write_text(json.dumps({"monitors": [{"name": "x", "type": "http", "url": "http://example.org"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="https"):
        sync.load_config(bad)


def test_duplicate_names_are_refused(sync, tmp_path):
    bad = tmp_path / "m.json"
    entry = {"name": "x", "type": "push"}
    bad.write_text(json.dumps({"monitors": [entry, entry]}), encoding="utf-8")
    with pytest.raises(ValueError, match="eindeutig"):
        sync.load_config(bad)


def test_the_compose_file_binds_the_ui_to_localhost_only():
    compose = yaml.safe_load((ROOT / "deploy" / "uptime-kuma" / "docker-compose.yml").read_text(encoding="utf-8"))
    service = compose["services"]["uptime-kuma"]
    assert all(str(port).startswith("127.0.0.1:") for port in service["ports"])
    assert ":latest" not in service["image"] and ":" in service["image"]
