"""Runs the real application against an in-memory MongoDB.

The gap this closes: everything that needs two people and stored data was
tested by nobody. The operator cannot play both sides of a result report in the
live system, and the unit tests replace the database with hand-written fakes -
which is how a fake that did not behave like MongoDB let real bugs through.

Here the routes, the dependencies and the database semantics are the real ones.
Only the storage engine is swapped for an in-memory one, so these tests need no
service, no container and no credentials, and run the same way on a laptop and
in CI.

What that does not cover: this is mongomock, not MongoDB. It behaves the same
for the operations the tournament code uses - documents, ``$set``, ``$push``,
``distinct``, upserts - but it is not the place to verify index behaviour,
transactions or aggregation pipelines.

For those: with ``FLOW_MONGO_URL`` set the same tests run against a real server
(#2200, ``flow_mongo.py``) - ``init_indexes`` for real, every test starts empty,
the database is gone afterwards. Without the variable nothing changes.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import sys
import uuid

from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient
from starlette.middleware.trustedhost import TrustedHostMiddleware

import flow_mongo


STAFF_ROLE = "superadmin"

# Was die Anwendung beim Import verlangt. Diese Werte gelten ausschließlich
# während des Imports und werden danach wieder entfernt: ein Test, der prüft,
# dass beim Lesen einer .env keine Geheimnisse in die Shell auslaufen, bekäme
# sonst diese hier zu sehen und schlüge fehl - zu Recht.
IMPORT_ENV = {
    "APP_ENV": "test",
    "JWT_SECRET": "flow-tests-secret-with-at-least-32-characters",
    "FRONTEND_URL": "http://localhost:3000",
    "CORS_ORIGINS": "http://localhost:3000",
    "MONGO_URL": "mongodb://127.0.0.1:27017",
    "DB_NAME": "tls_flow_tests",
    "DISABLE_SCHEDULER": "true",
    "SETTINGS_ENCRYPTION_KEY": "NQBHeGtQg5HYMo1HzvJtSQPN7X8YpJrZDvw-XMz0Bm8=",
    # Die Host-Prüfung der App bleibt aktiv - der Testhost wird angemeldet,
    # statt die Prüfung abzuschalten, damit sie mitgeprüft wird.
    "TRUSTED_HOSTS": "testserver",
}

_application = None


@contextlib.contextmanager
def _borrowed_environment(values: dict):
    """Lend the process these settings and take them back afterwards."""
    previous = dict(os.environ)
    os.environ.update(values)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(previous)


def refuse_app_without_test_host(modules=None) -> None:
    """Hält an, wenn ``server`` schon vor ``load_application`` geladen wurde - ohne den Testhost in der Host-Prüfung.

    Ein ``import server`` in einem Test ohne Harness baut die App mit der Umgebung der Shell; die Host-Liste steht dann
    ohne ``testserver`` fest. Ist das der erste Test eines Prozesses, bekommt jeder Ablauf-Test danach dort 400 „Invalid
    host header“ - nur auf dem Worker, den die Verteilung gerade so trifft (PR #2702, tausend rote Tests auf gw3).
    Hier steht dann der Grund statt tausend gleicher Fehler.
    """
    server = (sys.modules if modules is None else modules).get("server")
    if server is None:
        return
    hosts = [host for entry in server.app.user_middleware if entry.cls is TrustedHostMiddleware
             for host in entry.kwargs.get("allowed_hosts", ())]
    if IMPORT_ENV["TRUSTED_HOSTS"] not in hosts:
        raise RuntimeError(
            "server wurde vor load_application() außerhalb der Testumgebung importiert - die Host-Prüfung kennt "
            f"{IMPORT_ENV['TRUSTED_HOSTS']!r} nicht ({hosts}). Im Test die App über load_application() oder "
            "make_flow() holen, nicht per 'import server'.")


def load_application():
    """Import the application once, leaving no trace in the environment."""
    global _application
    if _application is None:
        refuse_app_without_test_host()
        with _borrowed_environment(IMPORT_ENV):
            import database
            import server
            from auth import get_current_user, get_optional_user

            _application = (database, server, get_current_user, get_optional_user)
    return _application


def new_id() -> str:
    return str(uuid.uuid4())


class Flow:
    """One test's application, database and current user."""

    def __init__(self, client: AsyncClient, db, *, real_mongo: bool = False):
        self.client = client
        self.db = db
        self.user: dict | None = None
        self.real_mongo = real_mongo

    # ------------------------------------------------ Wer gerade handelt
    async def add_user(self, *, role: str = "user", name: str | None = None) -> dict:
        """Create a user the way the routes expect to find one."""
        username = name or f"spieler-{new_id()[:8]}"
        # Auf echtem MongoDB gilt der eindeutige Index: Viele Tests nennen zwei Personen gleich („Spieler 1“) - das ist hier
        # der Anzeigename, das Konto braucht trotzdem einen eigenen Benutzernamen.
        if self.real_mongo and await self.db.users.find_one({"username": username}, {"_id": 1}):
            username = f"{username}-{new_id()[:8]}"
        user = {
            "id": new_id(),
            "username": username,
            "display_name": name or "Testspieler",
            "email": f"{new_id()[:8]}@example.test",
            "role": role,
            "is_active": True,
            # Der Adminbereich verlangt bestätigte Zwei-Faktor-Anmeldung.
            "mfa_enabled": True,
            "auth_mfa_verified": True,
            "privacy_policy_version": "2026-08-26",
        }
        await self.db.users.insert_one(dict(user))
        return user

    async def add_staff(self, name: str = "Turnierleitung") -> dict:
        return await self.add_user(role=STAFF_ROLE, name=name)

    def act_as(self, user: dict | None) -> None:
        self.user = user

    # ------------------------------------------------ Abkürzungen
    async def get(self, url, **kwargs):
        return await self.client.get(url, **kwargs)

    async def post(self, url, **kwargs):
        return await self.client.post(url, **kwargs)

    async def put(self, url, **kwargs):
        return await self.client.put(url, **kwargs)

    async def patch(self, url, **kwargs):
        return await self.client.patch(url, **kwargs)

    async def delete(self, url, **kwargs):
        return await self.client.delete(url, **kwargs)

    # ------------------------------------------------ Turnieraufbau
    async def create_tournament(self, **overrides) -> dict:
        """A tournament in the state the routes create it in.

        Written directly rather than through the create endpoint: that endpoint
        pulls in games, seasons and slugs, none of which these flows are about.
        """
        from services.competition_versions import new_competition_version_fields

        tournament = {
            "id": new_id(),
            "slug": f"turnier-{new_id()[:8]}",
            "title": "Testturnier",
            "format": "single_elim",
            "status": "registration_open",
            "visibility": "public",
            "max_participants": 4,
            "seeding_mode": "manual",
            "best_of": 1,
            "match_duration_minutes": 30,
            "team_mode": "solo",
            "result_entry_mode": "player_confirmed",
            **new_competition_version_fields(overrides.get("format") or "single_elim"),
            **overrides,
        }
        await self.db.tournaments.insert_one(dict(tournament))
        return tournament

    async def register(self, tournament: dict, user: dict, *, seed: int | None = None,
                       status: str = "approved") -> dict:
        registration = {
            "id": new_id(),
            "tournament_id": tournament["id"],
            "user_id": user["id"],
            "display_name": user.get("display_name"),
            "status": status,
            "seed": seed,
        }
        await self.db.tournament_registrations.insert_one(dict(registration))
        return registration

    async def with_participants(self, count: int, **tournament_fields) -> tuple[dict, list[dict], list[dict]]:
        """A tournament plus ``count`` approved participants, seeded 1..n."""
        tournament = await self.create_tournament(max_participants=count, **tournament_fields)
        users, registrations = [], []
        for index in range(1, count + 1):
            user = await self.add_user(name=f"Spieler {index}")
            users.append(user)
            registrations.append(await self.register(tournament, user, seed=index))
        return tournament, users, registrations

    async def start(self, tournament: dict) -> dict:
        """Put the tournament into the state that accepts results.

        The bracket is drawn while registration is open and results are only
        accepted once it runs - so a flow that plays matches has to cross that
        line, exactly as a real tournament does.
        """
        await self.db.tournaments.update_one(
            {"id": tournament["id"]}, {"$set": {"status": "live"}})
        tournament["status"] = "live"
        return tournament

    # ------------------------------------------------ Lesen
    async def matches(self, tournament: dict) -> list[dict]:
        return await self.db.matches_v2.find(
            {"tournament_id": tournament["id"]}, {"_id": 0}).to_list(500)

    async def match_for(self, tournament: dict, *registration_ids: str,
                        after_round: int = 0) -> dict | None:
        """The match those participants share, optionally in a later round."""
        wanted = set(registration_ids)
        for match in sorted(await self.matches(tournament), key=lambda m: m.get("round") or 0):
            if int(match.get("round") or 0) <= after_round:
                continue
            filled = {slot.get("registration_id") for slot in match.get("slots") or []}
            if wanted <= filled:
                return match
        return None

    async def reload(self, match: dict) -> dict:
        return await self.db.matches_v2.find_one({"id": match["id"]}, {"_id": 0})

    def registration_of(self, match: dict, index: int = 0) -> str | None:
        filled = [slot.get("registration_id") for slot in match.get("slots") or []
                  if slot.get("registration_id")]
        return filled[index] if index < len(filled) else None


def make_flow():
    """Build one isolated application, database and client.

    Returns the flow and a shutdown callable; the fixture owns the lifetime.
    """
    database, server, get_current_user, get_optional_user = load_application()

    mongo_url = flow_mongo.configured_url()
    if mongo_url:
        db_name = flow_mongo.prepare_database(database, mongo_url)
        mongo_client = flow_mongo.new_client(mongo_url)
        db = mongo_client[db_name]
    else:
        mongo_client = None
        db = AsyncMongoMockClient()["tls_flow_tests"]
    previous_db = database._db
    database._db = db

    transport = ASGITransport(app=server.app)
    client = AsyncClient(transport=transport, base_url="http://testserver")
    flow = Flow(client, db, real_mongo=bool(mongo_url))

    async def current_user() -> dict:
        # Wie ``get_current_user``: Zwei-Faktor Pflicht oder nur empfohlen (#2954) frisch aus der Datenbank.
        from services.admin_mfa_policy import refresh as refresh_admin_mfa_policy

        await refresh_admin_mfa_policy(db)
        if flow.user is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="Nicht angemeldet")
        return flow.user

    async def optional_user() -> dict | None:
        from services.admin_mfa_policy import refresh as refresh_admin_mfa_policy

        await refresh_admin_mfa_policy(db)
        return flow.user

    server.app.dependency_overrides[get_current_user] = current_user
    server.app.dependency_overrides[get_optional_user] = optional_user

    async def shutdown():
        await client.aclose()
        server.app.dependency_overrides.pop(get_current_user, None)
        server.app.dependency_overrides.pop(get_optional_user, None)
        database._db = previous_db
        if mongo_client is not None:
            mongo_client.close()

    return flow, shutdown


class InterleavedReads:
    """Lässt gleichzeitige Anfragen beim Lesen einer Sammlung aufeinander warten.

    mongomock antwortet sofort - zwei Anfragen per ``asyncio.gather`` liefen sonst brav nacheinander. Hier lesen
    die ersten ``parties`` Zugriffe auf ``collection`` alle den alten Stand, bevor eine weiterschreibt: so wie
    mehrere Worker auf echtem MongoDB. Wer statt Lesen-dann-Schreiben atomar bedingt schreibt, merkt davon nichts.
    Einsatz: ``monkeypatch.setattr(routes.modul, "get_db", lambda: gate)`` mit ``gate = InterleavedReads(...)``.

    ``before`` (#2553): nur diese Methoden halten an, und zwar vor dem Zugriff - z. B. ``before=("update_one",)``: die
    ersten ``parties`` Aufrufe von ``update_one`` laufen erst los, wenn alle Läufe dort angekommen sind. Gates lassen sich
    schachteln (``InterleavedReads(InterleavedReads(db, "a"), "b")``), wenn zwei Sammlungen gleichzeitig gelten.
    """

    def __init__(self, db, collection: str, parties: int = 2, timeout: float = 1.0, before: tuple[str, ...] = ()):
        self._db = db
        self._collection = collection
        self.before = tuple(before)
        self._parties = parties
        self._barrier = asyncio.Barrier(parties)
        self._timeout = timeout
        self._gated = 0

    def __getattr__(self, name):
        target = getattr(self._db, name)
        return _InterleavedCollection(target, self) if name == self._collection else target

    def __getitem__(self, name):
        return self.__getattr__(name)

    async def meet(self) -> None:
        if self._gated >= self._parties:
            return
        self._gated += 1
        with contextlib.suppress(asyncio.TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(self._barrier.wait(), self._timeout)


class _InterleavedCollection:
    def __init__(self, collection, gate: InterleavedReads):
        self._collection = collection
        self._gate = gate

    def __getattr__(self, name):
        target = getattr(self._collection, name)
        if name not in self._gate.before:
            return target

        async def gated(*args, **kwargs):
            await self._gate.meet()
            return await target(*args, **kwargs)
        return gated

    async def find_one(self, *args, **kwargs):
        if self._gate.before and "find_one" not in self._gate.before:
            # Mit ``before`` gilt nur, was dort steht - Lesen läuft dann ungebremst.
            return await self._collection.find_one(*args, **kwargs)
        if "find_one" in self._gate.before:
            await self._gate.meet()
            return await self._collection.find_one(*args, **kwargs)
        document = await self._collection.find_one(*args, **kwargs)
        await self._gate.meet()
        return document
