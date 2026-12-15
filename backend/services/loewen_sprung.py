"""Löwen-Sprung, Teil 2 (#3018): der Erfolg „Verirrt, aber flink“ für das Mini-Spiel auf der 404-Seite.

Das Spiel läuft ganz im Browser (``frontend/public/spiel/loewen-sprung.js``) - der Server sieht keine Runde, nur zwei
Meldungen der 404-Seite: „Runde beginnt“ und „Runde vorbei“. Damit niemand einfach 9999 Punkte schickt, prüft er:

- **Spieldauer gegen seine eigene Uhr.** Zum Start gibt er ein signiertes Startzeichen aus (Kontokennung und Zeitpunkt,
  HMAC mit einem eigenen, aus dem Server-Geheimnis abgeleiteten Schlüssel). Die gemeldete Spieldauer darf nicht länger
  sein als die Zeit, die seitdem bei ihm vergangen ist. Gespeichert wird dafür nichts.
- **Punkte gegen Höchsttempo.** Das Spiel zählt einen Punkt je 25 Einheiten Weg und ``COIN_POINTS`` je Münze. Der Löwe
  läuft mit mindestens ``START_SPEED``, wird um ``ACCELERATION`` je Sekunde schneller, höchstens ``MAX_SPEED``; Münzen
  kommen frühestens alle ``COIN_GAP`` Einheiten. Daraus folgt für jede Spieldauer, wie viele Punkte und Münzen
  höchstens möglich sind - und wie viele es mindestens sein müssen.
- **Rate-Limit** in der Route (``routes/loewen_sprung_routes.py``).

Eine Runde ab ``THRESHOLD`` Punkten setzt das Signal ``loewen_sprung`` (``SIGNAL_RULES[...]["server"]`` - ein Client
kann es nicht selbst melden), je Wiener Tag höchstens einmal. Auf der statischen Ausfallseite gibt es keinen Server und
damit keinen Erfolg. Die Werte hier müssen zum Spiel passen - ``tests/test_loewen_sprung_unit.py`` liest sie aus der
JS-Datei nach.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime

from models import now_utc

SIGNAL = "loewen_sprung"
THRESHOLD = 500

# Wie im Spiel (loewen-sprung.js).
START_SPEED = 250
MAX_SPEED = 560
ACCELERATION = 7
SCORE_UNIT = 25
COIN_POINTS = 25
COIN_GAP = 260
MAX_STEP = 0.05

# Spielraum: Netz zwischen Spielstart und Startzeichen, Rundung der Schritte im Spiel.
CLOCK_SLACK_SECONDS = 5.0
DISTANCE_SLACK = 50
# Ein Startzeichen gilt so lange - und länger dauert auch keine gewertete Runde.
MAX_RUN_SECONDS = 2 * 60 * 60

PURPOSE = "loewen-sprung-start"


def _secret() -> bytes:
    """Ein eigener Schlüssel nur für Startzeichen - wie bei den Sammel-Mail-Links aus JWT_SECRET abgeleitet, in
    Produktion Pflicht; lokal und in Tests ein fester Ersatz."""
    configured = os.environ.get("JWT_SECRET", "").strip()
    if not configured:
        if os.environ.get("APP_ENV", "development").strip().lower() in {"production", "prod"}:
            raise RuntimeError("JWT_SECRET is required in production.")
        configured = "tls-local-development-loewen-sprung"
    return hmac.new(configured.encode("utf-8"), b"loewen-sprung-start-key-v1", hashlib.sha256).digest()


def _signature(user_id: str, started_ms: int) -> str:
    digest = hmac.new(_secret(), f"{PURPOSE}:{user_id}:{started_ms}".encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")[:32]


def start_token(user_id: str, moment: datetime | None = None) -> str:
    """Das Startzeichen für eine Runde: Zeitpunkt (Millisekunden) und Signatur - taugt nur für dieses Konto."""
    started_ms = int((moment or now_utc()).timestamp() * 1000)
    return f"{started_ms}.{_signature(user_id, started_ms)}"


def elapsed_seconds(user_id: str, token: str | None, moment: datetime | None = None) -> float | None:
    """Wie lange das Startzeichen her ist - None, wenn es nicht zu diesem Konto passt, kaputt, aus der Zukunft oder zu
    alt ist."""
    raw_ms, _, signature = str(token or "").strip().partition(".")
    if not raw_ms.isdigit() or len(raw_ms) > 15 or not signature:
        return None
    started_ms = int(raw_ms)
    if not hmac.compare_digest(_signature(user_id, started_ms).encode("utf-8"), signature.encode("utf-8")):
        return None
    elapsed = ((moment or now_utc()).timestamp() * 1000 - started_ms) / 1000
    if elapsed < -CLOCK_SLACK_SECONDS or elapsed > MAX_RUN_SECONDS:
        return None
    return max(0.0, elapsed)


def max_distance(seconds: float) -> float:
    """Der weiteste Weg in ``seconds`` Spielzeit: erst schneller werden, dann mit Höchsttempo. Das Spiel rechnet in
    Schritten von höchstens ``MAX_STEP`` Sekunden mit dem Tempo am Ende des Schritts - das gibt bis zu
    ``ACCELERATION * MAX_STEP`` Einheiten je Sekunde mehr."""
    t = max(0.0, float(seconds))
    ramp = (MAX_SPEED - START_SPEED) / ACCELERATION
    if t <= ramp:
        distance = START_SPEED * t + ACCELERATION * t * t / 2
    else:
        distance = START_SPEED * ramp + ACCELERATION * ramp * ramp / 2 + MAX_SPEED * (t - ramp)
    return distance + ACCELERATION * MAX_STEP * t + DISTANCE_SLACK


def plausible(score: int, coins: int, seconds: float, elapsed: float) -> str | None:
    """None, wenn die Runde so gelaufen sein kann - sonst der Grund (für Protokoll und Tests)."""
    if seconds > elapsed + CLOCK_SLACK_SECONDS:
        return "dauer"
    if coins < 0 or score < coins * COIN_POINTS:
        return "muenzen"
    longest = max_distance(seconds)
    if coins > longest / COIN_GAP + 1:
        return "muenzen"
    walked = score - coins * COIN_POINTS
    if walked > longest / SCORE_UNIT + 1:
        return "tempo"
    # Langsamer als ``START_SPEED`` läuft der Löwe nie - wer lange spielt, hat auch einen langen Weg.
    if walked < START_SPEED * seconds / SCORE_UNIT - 2:
        return "tempo"
    return None


async def record_run(user_id: str) -> bool:
    """Eine gewertete Runde ab ``THRESHOLD`` Punkten: das Signal setzen (je Tag einmal). True, wenn es neu gezählt hat."""
    from services import achievement_counters as counters

    result = await counters.record_signal(user_id, SIGNAL, 1, trusted=True)
    return bool(result.get("accepted"))
