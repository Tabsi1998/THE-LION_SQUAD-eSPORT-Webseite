"""Mail-, Push- und FAQ-Links zeigen auf /mein-bereich (#2580).

Die alten Adressen (/profile?tab=…, /members/…, /my/…, /me/prizes, /account/…, /privacy-account) leiten im Web weiter
und die App kennt sie noch. Neue Links setzt der Server aber nur noch auf die Adressen unter /mein-bereich, damit
Mail, Glocke und App dieselbe Stelle öffnen. Bewusst ausgenommen sind:
- Reiter, die nicht zu Mein Bereich gehören: ?tab=inbox, friends, teams, achievements.
- Die Liste für robots.txt und die Pfad-Liste für Fehlerberichte. Sie nennen alte Adressen absichtlich.
- Der Rücksprung nach dem Verknüpfen einer Plattform (/profile?tab=socials&linked=…). Er ist ein App-Link und soll die
  App öffnen, /mein-bereich/profil ist bewusst keiner.
"""

from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
OLD = re.compile(
    r"/profile\?tab=(?:basic|gaming|socials|edit|notifications|security|sessions|appearance|calendar|about|privacy|invoices|prizes)"
    r"|(?:(?<=[\"'])|(?<=\{base\})|(?<=\{origin\}))/profile[\"']|/members/(?:area|membership|meetings|helfen|documents|news|benefits)\b"
    r"|/my/(?:prizes|penalties)\b|/me/prizes\b|/account/(?:invoices|documents)\b|/privacy-account\b"
)
# Datei → Zeilen-Bausteine, die eine alte Adresse absichtlich nennen.
ALLOWED = {
    "routes/phase_fg_routes.py": ("Disallow: ",),
    "services/ops_error_scrub.py": ('"/members/area", "/members/benefits"',),
    # API-Pfade (/api/account/…), keine Seiten.
    "routes/invoice_routes.py": ("/api/account/invoices",),
    "routes/document_routes.py": ("/api/account/",),
}


def _hits() -> list[str]:
    hits = []
    for folder in ("services", "routes"):
        for path in sorted((BACKEND / folder).rglob("*.py")):
            rel = path.relative_to(BACKEND).as_posix()
            allowed = ALLOWED.get(rel, ())
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if OLD.search(line) and not any(part in line for part in allowed):
                    hits.append(f"{rel}:{number}: {line.strip()[:120]}")
    return hits


def test_no_old_member_area_links_in_mails_and_push():
    hits = _hits()
    assert hits == [], "alte Adresse statt /mein-bereich/…:\n" + "\n".join(hits)


def test_platform_callback_stays_an_app_link():
    from services import platform_links

    target = platform_links.callback_target(linked="steam")
    assert target.endswith("/profile?tab=socials&linked=steam")


def test_guard_finds_an_old_link():
    sample = 'url="/me/prizes", kind="prize_pending"'
    assert OLD.search(sample)
    assert not OLD.search('url="/mein-bereich/rechnungen?tab=gewinne"')
    assert not OLD.search('url="/profile?tab=inbox&to=u-1"')
    assert OLD.search('url="/profile", kind="moderation"') and OLD.search('f"{base}/profile"')
    assert not OLD.search('self._get("/vereine/me/profile")') and not OLD.search('prefix="/api/profile"')
    assert not OLD.search('"https://www.roblox.com/users/{external_id}/profile"')
