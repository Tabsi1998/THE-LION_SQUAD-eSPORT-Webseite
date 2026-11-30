"""Wächter gegen tote Erfolge: Mitgliedskarte, App-Nutzer, Kalender im Griff, Konami, Verlaufen, Löwenbändiger und
Entdecker standen im Katalog, ihr Signal schickte aber niemand - sie waren für alle unerreichbar und hielten Kategorie-Meister
und Hundert Prozent offen. Dieser Test hält fest:

1. Jede Katalog-Metrik (Stufe mit Automatik) hat einen registrierten Zähler - in der Registry oder im alten Block.
2. Jedes Signal hat einen Sender: eine Stelle in Website (``frontend/src``) oder App (``mobile/src``), die ``recordSignal``
   mit diesem Namen aufruft - oder, bei Signalen, die nur der Server setzt (``server``), eine Stelle im Backend, die
   ``record_signal`` damit aufruft. Statisch per Codesuche, Tests zählen nicht.
3. Jeder Zähler einer erreichbaren Stufe liest nur Signale mit Sender (auch über andere Zähler, ``REGISTRY["…"]``).

Ein Signal ohne Sender ist nur erlaubt, wenn jede Gruppe, die es liest, nicht mehr erreichbar ist (``DEAD_ALLOWED``).
"""
import inspect
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import achievement_catalog as catalog  # noqa: E402
from services import achievement_counters as counters  # noqa: E402

# Signal → Grund, warum es (noch) keinen Sender hat. Jede Gruppe, die es liest, muss nicht mehr erreichbar sein.
DEAD_ALLOWED = {
    "tutorial_done": "Einen Rundgang gibt es weder auf der Website noch in der App - „Rundgang“ ist nicht mehr erreichbar.",
}
# Allgemeine Stellen, die Signale nur entgegennehmen oder zählen - sie senden selbst keines.
NOT_SENDERS = {"services/achievement_counters.py", "services/achievement_core.py", "routes/achievement_signal_routes.py"}


def _sources(root: Path, patterns: tuple[str, ...]) -> dict[str, str]:
    out = {}
    for pattern in patterns:
        for path in root.rglob(pattern):
            rel = path.relative_to(root).as_posix()
            if "node_modules" in rel or ".test." in path.name or rel.startswith("tests/") or "/__tests__/" in rel:
                continue
            out[rel] = path.read_text(encoding="utf-8", errors="replace")
    return out


def _mentions(text: str, name: str) -> bool:
    return re.search(r"""["'`]""" + re.escape(name) + r"""["'`]""", text) is not None


def senders() -> dict[str, set[str]]:
    """Signal → Stellen, die es melden."""
    clients = {f"frontend/src/{rel}": text for rel, text in _sources(ROOT / "frontend" / "src", ("*.js", "*.jsx")).items()}
    clients.update({f"mobile/src/{rel}": text for rel, text in _sources(ROOT / "mobile" / "src", ("*.ts", "*.tsx")).items()})
    server = {rel: text for rel, text in _sources(BACKEND, ("*.py",)).items() if rel not in NOT_SENDERS}
    found: dict[str, set[str]] = {name: set() for name in counters.SIGNAL_RULES}
    for name, rule in counters.SIGNAL_RULES.items():
        if not rule.get("server"):
            found[name] |= {rel for rel, text in clients.items() if "recordSignal(" in text and _mentions(text, name)}
        found[name] |= {f"backend/{rel}" for rel, text in server.items() if "record_signal(" in text and _mentions(text, name)}
    return found


def reachable_metrics() -> dict[str, set[str]]:
    """Bedingungsschlüssel → Gruppen mit einer automatischen Stufe darauf, die noch erreichbar ist."""
    groups = {g["code"]: g for g in catalog.ACHIEVEMENT_GROUPS}
    out: dict[str, set[str]] = {}
    for tier in catalog.ACHIEVEMENT_TIERS:
        group = groups.get(tier["group_code"]) or {}
        key = tier.get("condition_key")
        if not key or tier.get("manual_only") or group.get("is_negative") or group.get("retired") or tier.get("retired"):
            continue
        out.setdefault(key, set()).add(group["code"])
    return out


def signals_read_by(key: str, seen: set[str] | None = None) -> set[str]:
    """Die Signale, die ein Zähler liest - auch über andere Zähler der Registry."""
    seen = seen if seen is not None else set()
    if key in seen or key not in counters.REGISTRY:
        return set()
    seen.add(key)
    source = inspect.getsource(counters.REGISTRY[key].compute)
    names = {name for name in counters.SIGNAL_RULES if _mentions(source, name)}
    for other in re.findall(r"""REGISTRY\[["']([a-z0-9_]+)["']\]""", source):
        names |= signals_read_by(other, seen)
    return names


def test_jede_katalog_metrik_hat_einen_registrierten_zaehler():
    known = set(counters.REGISTRY) | set(counters.LEGACY_KEYS)
    missing = sorted(set(reachable_metrics()) - known)
    assert missing == [], f"Ohne Zähler: {missing}"


def test_jedes_signal_hat_einen_sender_in_website_app_oder_server():
    found = senders()
    dead = sorted(name for name, where in found.items() if not where and name not in DEAD_ALLOWED)
    assert dead == [], f"Signale ohne Sender - der Erfolg wäre nicht zu schaffen: {dead}"
    # Ein erlaubtes totes Signal liest keine erreichbare Gruppe - sonst gehört ein Sender her.
    metrics = reachable_metrics()
    for name in DEAD_ALLOWED:
        readers = {key for key in metrics if name in signals_read_by(key)}
        assert not readers, f"{name} hat keinen Sender, wird aber von erreichbaren Stufen gelesen: {sorted(readers)}"


def test_signale_die_nur_der_server_setzt_haben_einen_sender_im_backend():
    found = senders()
    for name, rule in counters.SIGNAL_RULES.items():
        if rule.get("server"):
            assert found[name] and all(where.startswith("backend/") for where in found[name]), name


def test_jeder_signal_zaehler_einer_erreichbaren_stufe_liest_nur_signale_mit_sender():
    found = senders()
    problems = {}
    for key, groups in sorted(reachable_metrics().items()):
        if key not in counters.REGISTRY or "signal" not in counters.REGISTRY[key].sources:
            continue
        silent = sorted(name for name in signals_read_by(key) if not found.get(name))
        if silent:
            problems[key] = {"gruppen": sorted(groups), "signale_ohne_sender": silent}
    assert problems == {}, problems


def test_der_waechter_erkennt_einen_toten_erfolg():
    """Gegenprobe: ein Signal, das nirgends gemeldet wird, fällt auf - eine bloße Erwähnung (Motiv-Name) ist kein Sender."""
    assert _mentions('keyboard: "konami",', "konami") and "recordSignal(" not in 'keyboard: "konami",'
    found = senders()
    assert "frontend/src/components/achievements/badgeArt.jsx" not in found["konami"]
    assert signals_read_by("app_user_stage") >= {"app_open"}, "über REGISTRY[\"app_days\"]"
