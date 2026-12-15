# Erreichbarkeits-Wächter (Uptime Kuma)

Ein kleiner Wächter von außen: Er ruft jede Minute die öffentlichen Gesundheitsadressen auf und meldet
einen Ausfall (und die Rückkehr) per Discord. Er sieht nur öffentliche Adressen, nie Zugänge oder Personendaten.
Ergänzt die Auto-Checks der Website ([BETRIEB](BETRIEB.md)): die laufen in der Website selbst und können
nicht melden, wenn die ganze Website weg ist.

Stand (#3058): vorbereitet und lokal getestet, **im Betrieb noch nicht eingeschaltet**.

## Prüfpunkte

Quelle ist [`deploy/uptime-kuma/monitors.json`](../deploy/uptime-kuma/monitors.json).

| Prüfpunkt | Adresse | Takt | Meldung nach |
| --- | --- | --- | --- |
| Website | `https://lionsquad.at/health` (über Cloudflare und Proxy; Zertifikat-Ablauf wird mitgeprüft) | 60 s | 2 Fehlversuchen |
| API lebt | `https://lionsquad.at/api/health/live` | 60 s | 2 Fehlversuchen |
| API bereit | `https://lionsquad.at/api/health/ready` (Datenbank, Speicher, Planer, Migrationen) | 120 s | 2 Fehlversuchen |
| OmniFM erreichbar | `https://omnifm.xyz/api/health` (Zertifikat-Ablauf wird mitgeprüft) | 60 s | 2 Fehlversuchen |
| OmniFM: alle Bots bereit | derselbe Aufruf, Bedingung `bots > 0 und readyBots = bots` | 120 s | 3 Fehlversuchen |
| Discord-Bot der Website (Herzschlag) | Push-Adresse von Kuma, der Bot pingt sie an | 15 min | 1 Fehlversuch |

Der Herzschlag des Website-Bots ist **ausgeschaltet angelegt**: Der Bot pingt noch nicht, eingeschaltet
würde er sofort Alarm schlagen. Folgeteil: der Bot (und bei Bedarf OmniFM-Worker) ruft nach jedem gesunden
Lauf die Push-Adresse auf – dafür ist eine Änderung im jeweiligen Code nötig, sie gehört in ein eigenes Issue.

## Meldeweg

Ein Discord-Webhook in den Betriebskanal. Die Adresse steht **nie** im Repository und nie in einer Ausgabe:
Sie wird beim Abgleich aus der Umgebungsvariable `KUMA_DISCORD_WEBHOOK_URL` gelesen (Paperclip-Secret bzw.
Datei mit Rechten 600 auf dem Wächter-Rechner). Kuma meldet bei Ausfall und bei Wiederkehr.

## Aufbau und lokaler Test

```bash
# 1. Wächter starten (nur 127.0.0.1, Daten im Volume kuma-data)
docker compose -f deploy/uptime-kuma/docker-compose.yml up -d

# 2. Prüfpunkte abgleichen (idempotent; --dry-run zeigt nur, was passieren würde)
python3 -m venv .venv-kuma && .venv-kuma/bin/pip install uptime-kuma-api
KUMA_URL=http://127.0.0.1:3001 KUMA_USER=… KUMA_PASSWORD=… KUMA_DISCORD_WEBHOOK_URL=… \
  .venv-kuma/bin/python scripts/uptime-kuma-sync.py --setup     # --setup nur beim allerersten Mal
```

Zum Ausprobieren ohne Folgen: anderer Port (`KUMA_PORT=33001`), anderer Projektname (`-p kuma-test`),
ein ausgedachter Webhook, danach `docker compose -p kuma-test down -v`. Das Skript legt nichts an, löscht
nichts und ändert nur, was in `monitors.json` steht; ein zweiter Lauf meldet überall „unverändert“.

Hinweise:
- Kuma 2 fragt beim ersten Start sonst im Browser nach der Datenbank; die Compose-Datei setzt SQLite.
- `uptime-kuma-api` kennt Kuma 2 nur teilweise; das Skript ergänzt das Pflichtfeld `conditions` und den
  JSON-Vergleich selbst. Beim Anheben der Kuma-Version (Pin in der Compose-Datei) den Abgleich einmal lokal laufen lassen.
- Der Wächter gehört auf einen **anderen Rechner als die Website**, sonst fällt er mit ihr aus.
- Die Oberfläche bleibt an `127.0.0.1`; Zugriff per SSH-Tunnel. Soll sie von außen erreichbar sein, nur hinter
  einem Proxy mit eigener Anmeldung.
