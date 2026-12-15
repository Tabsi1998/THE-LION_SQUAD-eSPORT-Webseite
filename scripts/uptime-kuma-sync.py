#!/usr/bin/env python3
"""Gleicht Uptime Kuma mit deploy/uptime-kuma/monitors.json ab (#3058).

Idempotent: Prüfpunkte werden über den Namen gefunden, fehlende angelegt, abweichende nachgezogen, nichts
gelöscht. Der Discord-Webhook kommt aus der Umgebungsvariable, die in monitors.json steht - nie aus einer Datei
im Repository und nie in die Ausgabe.

  KUMA_URL=http://127.0.0.1:3001 KUMA_USER=... KUMA_PASSWORD=... KUMA_DISCORD_WEBHOOK_URL=... \\
    scripts/uptime-kuma-sync.py [--dry-run] [--setup]

--setup legt beim allerersten Start das Konto an (frische Installation). --dry-run ändert nichts.
Abhängigkeit: ``pip install uptime-kuma-api`` (nur für dieses Skript, nicht Teil der Website).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "deploy" / "uptime-kuma" / "monitors.json"
# Felder, die der Abgleich vergleicht und nachzieht.
MANAGED = ("url", "interval", "retryInterval", "maxretries", "expiryNotification", "jsonPath", "jsonPathOperator", "expectedValue")


def load_config(path: Path = CONFIG) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    names = [m["name"] for m in data["monitors"]]
    if len(names) != len(set(names)):
        raise ValueError("Prüfpunkt-Namen müssen eindeutig sein")
    for m in data["monitors"]:
        if m["type"] not in ("http", "json-query", "push"):
            raise ValueError(f"Typ nicht vorgesehen: {m['type']}")
        if m["type"] != "push" and not str(m.get("url", "")).startswith("https://"):
            raise ValueError(f"{m['name']}: nur https-Adressen")
    return data


def monitor_kwargs(entry: dict, type_map: dict, notification_id: int | None) -> dict:
    kwargs = {k: v for k, v in entry.items() if not k.startswith("_") and k not in ("type", "enabled")}
    kwargs["type"] = type_map[entry["type"]]
    kwargs.setdefault("accepted_statuscodes", ["200-299"])
    if notification_id is not None:
        kwargs["notificationIDList"] = {notification_id: True}
    return kwargs


def notified(monitor: dict, notification_id: int) -> bool:
    """Hängt der Meldeweg am Prüfpunkt? Je nach Version Liste oder Zuordnung, Schlüssel evtl. als Text."""
    ids = monitor.get("notificationIDList") or {}
    if isinstance(ids, dict):
        return bool(ids.get(notification_id) or ids.get(str(notification_id)))
    return notification_id in ids


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--setup", action="store_true", help="Konto bei frischer Installation anlegen")
    args = parser.parse_args(argv)

    config = load_config()
    try:
        user, password = os.environ["KUMA_USER"], os.environ["KUMA_PASSWORD"]
    except KeyError as exc:
        print(f"Umgebungsvariable fehlt: {exc.args[0]}", file=sys.stderr)
        return 2
    webhook = os.environ.get(config["notification"]["webhook_env"], "")
    if not webhook and not args.dry_run:
        print(f"{config['notification']['webhook_env']} fehlt - ohne Meldeweg wird nichts eingerichtet.", file=sys.stderr)
        return 2

    from uptime_kuma_api import MonitorType, NotificationType, UptimeKumaApi

    type_map = {"http": MonitorType.HTTP, "json-query": MonitorType.JSON_QUERY, "push": MonitorType.PUSH}

    class Kuma2Api(UptimeKumaApi):
        """uptime-kuma-api kennt das Pflichtfeld ``conditions`` von Kuma 2 nicht (SQLITE_CONSTRAINT beim Anlegen)."""

        def _build_monitor_data(self, *a, jsonPathOperator=None, **kw):
            data = super()._build_monitor_data(*a, **kw)
            data.setdefault("conditions", [])
            if jsonPathOperator:  # Feld von Kuma 2, die Bibliothek reicht es nicht durch
                data["jsonPathOperator"] = jsonPathOperator
            return data

    api = Kuma2Api(os.environ.get("KUMA_URL", "http://127.0.0.1:3001"))
    try:
        if args.setup and not args.dry_run and api.need_setup():
            api.setup(user, password)
            print("Konto angelegt.")
        api.login(user, password)

        notification_id = None
        wanted = config["notification"]["name"]
        existing = next((n for n in api.get_notifications() if n["name"] == wanted), None)
        if existing:
            notification_id = existing["id"]
            print(f"Meldeweg vorhanden: {wanted}")
        elif args.dry_run:
            print(f"[dry-run] Meldeweg würde angelegt: {wanted}")
        else:
            created = api.add_notification(
                name=wanted, type=NotificationType.DISCORD, discordWebhookUrl=webhook,
                discordUsername="Wächter", isDefault=False, applyExisting=False,
            )
            notification_id = created["id"]
            print(f"Meldeweg angelegt: {wanted}")

        by_name = {m["name"]: m for m in api.get_monitors()}
        for entry in config["monitors"]:
            name = entry["name"]
            kwargs = monitor_kwargs(entry, type_map, notification_id)
            current = by_name.get(name)
            if current is None:
                print(f"{'[dry-run] ' if args.dry_run else ''}anlegen: {name}")
                if not args.dry_run:
                    created = api.add_monitor(**kwargs)
                    if entry.get("enabled", True) is False:
                        api.pause_monitor(created["monitorID"])
                continue
            diff = [k for k in MANAGED if k in entry and current.get(k) != entry[k]]
            if notification_id is not None and not notified(current, notification_id):
                diff.append("notificationIDList")
            if diff:
                print(f"{'[dry-run] ' if args.dry_run else ''}angleichen ({', '.join(diff)}): {name}")
                if not args.dry_run:
                    api.edit_monitor(current["id"], **kwargs)
            else:
                print(f"unverändert: {name}")
    finally:
        api.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
