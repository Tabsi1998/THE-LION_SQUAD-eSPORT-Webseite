"""Löwen-Sprung, Teil 2 (#3018): die Prüfung am Server ohne Datenbank.

- Die Spielwerte im Server passen zum Spiel (frontend/public/spiel/loewen-sprung.js) - sonst lehnt er echte Runden ab
  oder lässt zu viel durch.
- Das Startzeichen taugt nur für das eigene Konto, nicht aus der Zukunft und nicht ewig.
- Punkte gegen Spieldauer und Höchsttempo: echte Runden gehen durch, zu schnelle, zu kurze oder erfundene nicht.
"""
import pathlib
import re
import sys
from datetime import timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from models import now_utc  # noqa: E402
from services import loewen_sprung as game  # noqa: E402

GAME_JS = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "public" / "spiel" / "loewen-sprung.js"


def _js_constant(text: str, name: str) -> float:
    match = re.search(rf"(?:export )?const {name} = ([0-9.]+);", text)
    assert match, name
    return float(match.group(1))


def test_spielwerte_passen_zum_spiel():
    text = GAME_JS.read_text(encoding="utf-8")
    assert _js_constant(text, "START_SPEED") == game.START_SPEED
    assert _js_constant(text, "MAX_SPEED") == game.MAX_SPEED
    assert _js_constant(text, "ACCELERATION") == game.ACCELERATION
    assert _js_constant(text, "COIN_POINTS") == game.COIN_POINTS
    # Punkte aus dem Weg, kürzester Abstand zwischen Münzen, längster Schritt.
    assert f"Math.floor(game.distance / {game.SCORE_UNIT})" in text
    assert f"game.nextCoin = {game.COIN_GAP} + random()" in text
    assert f"Math.max(Number(dt) || 0, 0), {game.MAX_STEP})" in text


def test_startzeichen_nur_fuer_das_eigene_konto():
    start = now_utc() - timedelta(seconds=40)
    token = game.start_token("konto-a", start)
    assert 39 <= game.elapsed_seconds("konto-a", token) <= 41
    assert game.elapsed_seconds("konto-b", token) is None
    millis, _, signature = token.partition(".")
    assert game.elapsed_seconds("konto-a", f"{int(millis) - 60_000}.{signature}") is None
    for broken in (None, "", "abc", "123", f"{millis}.", f"x{millis}.{signature}"):
        assert game.elapsed_seconds("konto-a", broken) is None


def test_startzeichen_nicht_aus_der_zukunft_und_nicht_ewig():
    future = game.start_token("konto-a", now_utc() + timedelta(minutes=5))
    assert game.elapsed_seconds("konto-a", future) is None
    old = game.start_token("konto-a", now_utc() - timedelta(seconds=game.MAX_RUN_SECONDS + 60))
    assert game.elapsed_seconds("konto-a", old) is None


def _simulate(seconds: float, step: float = 1 / 60) -> float:
    """Der Weg wie im Spiel: Tempo am Ende jedes Schritts."""
    time = distance = 0.0
    while time < seconds - 1e-9:
        dt = min(step, seconds - time)
        time += dt
        distance += min(game.MAX_SPEED, game.START_SPEED + time * game.ACCELERATION) * dt
    return distance


def test_hoechster_weg_deckt_das_spiel_auch_mit_langen_schritten():
    for seconds in (1, 10, 44, 45, 60, 300):
        for step in (1 / 120, 1 / 60, 0.05):
            assert _simulate(seconds, step) <= game.max_distance(seconds), (seconds, step)
    # Aber nicht viel mehr: der Spielraum bleibt klein.
    assert game.max_distance(60) - _simulate(60) < 100


def test_echte_runden_gehen_durch():
    for seconds, coins in ((20, 0), (30, 5), (60, 12), (120, 40)):
        walked = int(_simulate(seconds) // game.SCORE_UNIT)
        score = walked + coins * game.COIN_POINTS
        assert game.plausible(score, coins, seconds, elapsed=seconds + 0.5) is None, (seconds, coins)
    # Mit Pause: die Spieldauer ist kürzer als die vergangene Zeit.
    assert game.plausible(int(_simulate(40) // 25), 0, 40, elapsed=300) is None
    # Das Startzeichen kam etwas später an als der Spielstart.
    assert game.plausible(int(_simulate(40) // 25), 0, 40, elapsed=38.5) is None


def test_erfundene_runden_fallen_durch():
    # Länger gespielt, als seit dem Start vergangen ist.
    assert game.plausible(600, 0, 50, elapsed=10) == "dauer"
    # 500 Punkte in zehn Sekunden schafft auch der schnellste Löwe nicht.
    assert game.plausible(500, 0, 10, elapsed=10) == "tempo"
    assert game.plausible(500, 4, 10, elapsed=10) == "tempo"
    # Mehr Münzen, als auf der Strecke liegen können, oder Münzpunkte ohne Münzen.
    assert game.plausible(40 * 25 + 100, 40, 20, elapsed=20) == "muenzen"
    assert game.plausible(10, 1, 20, elapsed=20) == "muenzen"
    # Lange gespielt, aber kaum Weg: so langsam läuft der Löwe nie.
    assert game.plausible(500, 0, 300, elapsed=300) == "tempo"
