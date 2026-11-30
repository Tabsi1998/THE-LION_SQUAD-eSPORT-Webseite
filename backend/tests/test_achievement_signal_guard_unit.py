"""Wächter gegen tote Erfolge: Mitgliedskarte, App-Nutzer, Kalender im Griff, Konami, Verlaufen, Löwenbändiger und
Entdecker standen im Katalog, ihr Signal schickte aber niemand - sie waren für alle unerreichbar und hielten Kategorie-Meister
und Hundert Prozent offen. Dieser Test hält fest:

1. Jede Katalog-Metrik (Stufe mit Automatik) hat einen registrierten Zähler - in der Registry oder im alten Block.
2. Jedes Signal hat einen Sender: ein echter Aufruf ``recordSignal(NAME …)`` in Website (``frontend/src``) oder App
   (``mobile/src``) - oder, bei Signalen, die nur der Server setzt (``server``), ein Aufruf ``record_signal(…, NAME …)`` im
   Backend. Der Name muss das Argument des Aufrufs sein (als Text oder als Konstante mit Text - in derselben Datei oder
   importiert), Kommentare zählen nicht, eine bloße Erwähnung neben einem fremden Aufruf auch nicht. Im Backend muss die
   Funktion mit dem Aufruf selbst aufgerufen werden (oder eine Route sein). Statisch per Codesuche, Tests zählen nicht.
3. Jeder Zähler einer erreichbaren Stufe liest nur Signale mit Sender (auch über andere Zähler, ``REGISTRY["…"]``).

Ein Signal ohne Sender ist nur erlaubt, wenn jede Gruppe, die es liest, nicht mehr erreichbar ist (``DEAD_ALLOWED``).
"""
import ast
import inspect
import posixpath
import re
import sys
from pathlib import Path

import pytest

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


# ------------------------------------------------------------------ Website und App: echte recordSignal-Aufrufe

def strip_js_comments(text: str) -> str:
    """Kommentare entfernen, Zeichenketten (auch mit „//“ darin) stehen lassen."""
    out, i, n, quote = [], 0, len(text), None
    while i < n:
        ch = text[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'`":
            quote = ch
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            out.append(" ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


_JS_CALL = re.compile(r"""(?<!function )(?<![\w$])(?:[\w$]+\.)?recordSignal\(\s*(?:(["'`])([^"'`]*)\1|([A-Za-z_$][\w$]*))""")
_JS_CONST = re.compile(r"""(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::\s*[\w<>\[\] |]+)?=\s*(["'])([^"']*)\2""")
_JS_IMPORT = re.compile(r"""import\s*\{([^}]*)\}\s*from\s*["']([^"']+)["']""")
_JS_EXTENSIONS = ("", ".js", ".jsx", ".ts", ".tsx", "/index.js", "/index.jsx", "/index.ts", "/index.tsx")


def _resolve_module(clients: dict[str, str], current: str, spec: str) -> str | None:
    if spec.startswith("@/"):
        base = "frontend/src/" + spec[2:]
    elif spec.startswith("."):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(current), spec))
    else:
        return None
    return next((base + ext for ext in _JS_EXTENSIONS if base + ext in clients), None)


def _js_constant(clients: dict[str, str], rel: str, ident: str, depth: int = 0) -> str | None:
    """Der Text hinter einer Konstanten: in derselben Datei oder über ``import { … } from``."""
    code = strip_js_comments(clients[rel])
    for name, _quote, value in _JS_CONST.findall(code):
        if name == ident:
            return value
    if depth > 3:
        return None
    for names, spec in _JS_IMPORT.findall(code):
        for part in names.split(","):
            pieces = part.strip().split(" as ")
            if pieces[-1].strip() == ident:
                target = _resolve_module(clients, rel, spec)
                return _js_constant(clients, target, pieces[0].strip(), depth + 1) if target else None
    return None


def client_signals(clients: dict[str, str]) -> dict[str, set[str]]:
    """Stelle → Signale, die dort tatsächlich gemeldet werden."""
    out: dict[str, set[str]] = {}
    for rel, text in clients.items():
        for _quote, literal, ident in _JS_CALL.findall(strip_js_comments(text)):
            name = literal if not ident else _js_constant(clients, rel, ident)
            if name:
                out.setdefault(rel, set()).add(name)
    return out


# ------------------------------------------------------------------ Server: record_signal in einer Funktion, die jemand aufruft

ROUTE_DECORATORS = {"get", "post", "put", "patch", "delete", "websocket", "api_route", "on_event"}


def _call_name(node: ast.AST) -> str | None:
    func = getattr(node, "func", None)
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _module_constants(tree: ast.Module) -> dict[str, str]:
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            out.update({target.id: node.value.value for target in node.targets if isinstance(target, ast.Name)})
    return out


def _imported(tree: ast.Module) -> dict[str, tuple[str, str]]:
    """Name → (Modulpfad, Name dort) aus ``from x.y import NAME``."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                out[alias.asname or alias.name] = (node.module.replace(".", "/") + ".py", alias.name)
    return out


def _is_route(func: ast.AST) -> bool:
    return any(isinstance(dec, ast.Call) and _call_name(dec) in ROUTE_DECORATORS for dec in getattr(func, "decorator_list", []))


def _calls_in(node: ast.AST, wanted: set[str], owner: str | None = None):
    """(aufgerufener Name, aufrufende Funktion) für jeden Aufruf eines gesuchten Namens."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from _calls_in(child, wanted, child.name)
            continue
        if isinstance(child, ast.Call) and _call_name(child) in wanted:
            yield _call_name(child), owner
        yield from _calls_in(child, wanted, owner)


def server_signals(server: dict[str, str]) -> dict[str, set[str]]:
    """Stelle → Signale, die dort über ``record_signal(…, NAME …)`` gesetzt werden - nur in Funktionen, die jemand aufruft."""
    trees: dict[str, ast.Module] = {}

    def tree(rel: str) -> ast.Module:
        if rel not in trees:
            trees[rel] = ast.parse(server[rel])
        return trees[rel]

    # Die Funktionen mit einem record_signal-Aufruf.
    found: list[tuple[str, ast.AST, ast.Call]] = []
    for rel, text in server.items():
        if "record_signal(" not in text:
            continue
        for func in ast.walk(tree(rel)):
            if isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found += [(rel, func, node) for node in ast.walk(func) if isinstance(node, ast.Call) and _call_name(node) == "record_signal"]
    wanted = {func.name for _rel, func, _call in found}
    # Wer ruft diese Funktionen auf - je Datei, mit der aufrufenden Funktion (Selbstaufrufe zählen nicht).
    callers: dict[str, list[tuple[str, str | None]]] = {}
    pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(wanted))) + r")\s*\(") if wanted else None
    for rel, text in server.items():
        if pattern and pattern.search(text):
            for name, owner in _calls_in(tree(rel), wanted):
                callers.setdefault(name, []).append((rel, owner))

    def is_called(rel: str, func: ast.AST) -> bool:
        if _is_route(func):
            return True
        private = func.name.startswith("_")
        return any(owner != func.name and (where == rel or not private) for where, owner in callers.get(func.name, []))

    def resolve(rel: str, node: ast.AST | None) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            constants = _module_constants(tree(rel))
            if node.id in constants:
                return constants[node.id]
            source = _imported(tree(rel)).get(node.id)
            if source and source[0] in server:
                return _module_constants(tree(source[0])).get(source[1])
        return None

    out: dict[str, set[str]] = {}
    for rel, func, call in found:
        if not is_called(rel, func):
            continue
        arg = call.args[1] if len(call.args) > 1 else next((kw.value for kw in call.keywords if kw.arg == "name"), None)
        name = resolve(rel, arg)
        if name:
            out.setdefault(f"backend/{rel}", set()).add(name)
    return out


_REAL_SOURCES = _sources
_SENDERS_CACHE: dict[str, dict[str, set[str]]] = {}


def senders() -> dict[str, set[str]]:
    """Signal → Stellen, die es melden. Mit den echten Quellen einmal je Lauf berechnet."""
    if _sources is _REAL_SOURCES:
        if "real" not in _SENDERS_CACHE:
            _SENDERS_CACHE["real"] = _senders()
        return {name: set(where) for name, where in _SENDERS_CACHE["real"].items()}
    return _senders()


def _senders() -> dict[str, set[str]]:
    clients ={f"frontend/src/{rel}": text for rel, text in _sources(ROOT / "frontend" / "src", ("*.js", "*.jsx")).items()}
    clients.update({f"mobile/src/{rel}": text for rel, text in _sources(ROOT / "mobile" / "src", ("*.ts", "*.tsx")).items()})
    server = {rel: text for rel, text in _sources(BACKEND, ("*.py",)).items() if rel not in NOT_SENDERS}
    found: dict[str, set[str]] = {name: set() for name in counters.SIGNAL_RULES}
    from_clients = client_signals(clients)
    from_server = server_signals(server)
    for name, rule in counters.SIGNAL_RULES.items():
        if not rule.get("server"):
            found[name] |= {rel for rel, names in from_clients.items() if name in names}
        found[name] |= {rel for rel, names in from_server.items() if name in names}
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
    found = senders()
    assert "frontend/src/components/achievements/badgeArt.jsx" not in found["konami"]
    assert found["konami"] == {"frontend/src/seasons/secretFinds.js"}
    assert "backend/services/achievement_triggers.py" in found["member_card_added"]
    assert signals_read_by("app_user_stage") >= {"app_open"}, "über REGISTRY[\"app_days\"]"


def _fake(monkeypatch, *, front: dict | None = None, back: dict | None = None) -> None:
    def fake_sources(root, patterns):
        root = Path(root)
        if root == ROOT / "frontend" / "src":
            return dict(front or {})
        if root == BACKEND:
            return dict(back or {})
        return {}

    monkeypatch.setitem(globals(), "_sources", fake_sources)


@pytest.mark.parametrize("code", [
    pytest.param('recordSignal("lost_404");\n// TODO: irgendwann "konami" melden\n', id="Kommentar"),
    pytest.param('recordSignal("lost_404");\n/* recordSignal("konami") */\n', id="Block-Kommentar"),
    pytest.param('recordSignal("lost_404");\nconst x = { art: "konami" };\n', id="Erwähnung neben fremdem Aufruf"),
    pytest.param('export function recordSignal(name) { return name; }\nconst y = "konami";\n', id="nur die Definition"),
])
def test_kein_sender_ohne_echten_aufruf(monkeypatch, code):
    _fake(monkeypatch, front={"seasons/fake.js": code})
    assert senders()["konami"] == set()


def test_ein_echter_aufruf_zaehlt_auch_ueber_konstante_und_import(monkeypatch):
    _fake(monkeypatch, front={
        "seasons/names.js": 'export const KONAMI = "konami";\n',
        "seasons/fake.js": 'import { KONAMI as K } from "./names";\nconst URL = "https://example.test//x";\nrecordSignal(K);\n',
        "seasons/other.js": 'const LOST = "lost_404";\nvoid recordSignal(LOST, { onceIf: false });\n',
    })
    found = senders()
    assert found["konami"] == {"frontend/src/seasons/fake.js"} and found["lost_404"] == {"frontend/src/seasons/other.js"}


def test_ein_server_helfer_zaehlt_nur_wenn_ihn_jemand_aufruft(monkeypatch):
    helper = 'X = "member_card_added"\nasync def note(uid):\n    await counters.record_signal(uid, X, 1, trusted=True)\n'
    _fake(monkeypatch, back={"services/unbenutzt.py": helper})
    assert senders()["member_card_added"] == set(), "eine Hilfsfunktion, die niemand aufruft, sendet nichts"
    _fake(monkeypatch, back={"services/unbenutzt.py": helper + "# note(uid) - nur ein Kommentar\n"})
    assert senders()["member_card_added"] == set()
    _fake(monkeypatch, back={"services/genutzt.py": helper, "routes/karte.py": "from services.genutzt import note\n\nasync def karte(user):\n    await note(user['id'])\n"})
    assert senders()["member_card_added"] == {"backend/services/genutzt.py"}
    # Ein Name aus einer Variablen ist kein Sender - der Name muss am Aufruf stehen.
    generic = 'async def once(uid, name):\n    await counters.record_signal(uid, name, 1, trusted=True)\n\nasync def card(uid):\n    await once(uid, "member_card_added")\n'
    _fake(monkeypatch, back={"services/allgemein.py": generic})
    assert senders()["member_card_added"] == set()


def test_eine_route_ist_aufgerufen(monkeypatch):
    route = 'from services.achievement_triggers import CALENDAR_SIGNAL\n\n@router.get("/feed")\nasync def feed(user):\n    await counters.record_signal(user, CALENDAR_SIGNAL, 1, trusted=True)\n'
    _fake(monkeypatch, back={"routes/feed.py": route, "services/achievement_triggers.py": 'CALENDAR_SIGNAL = "calendar_used"\n'})
    assert senders()["calendar_used"] == {"backend/routes/feed.py"}
