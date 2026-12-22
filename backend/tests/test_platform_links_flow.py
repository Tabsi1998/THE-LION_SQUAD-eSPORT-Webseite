"""Plattform-Konten verknüpfen (#260): Discord und Twitch per OAuth2, Steam per OpenID - das Feld
wird befüllt und „verifiziert“; ein Konto gehört einem Nutzer; Handänderung nimmt das Häkchen."""
import json
import pathlib
import sys
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import platform_links  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


class FakePlatforms:
    """Antwortet wie Discord, Twitch und Steam - und merkt sich, was gefragt wurde."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict]] = []
        self.discord_user = {"id": "123456789012345678", "username": "paula", "global_name": "Paula B."}
        self.twitch_user = {"id": "44556677", "login": "paulaplays", "display_name": "PaulaPlays"}
        self.steam_valid = True
        self.steam_name = "Paula auf Steam"
        self.app_redirects = ["http://localhost:3000/api/platform-links/discord/callback"]
        self.mastodon_registrations = 0
        self.bluesky_nonce_seen = False
        self.bluesky_challenge = ""
        self.dpop_thumbprints: set[str] = set()

    def transport(self):
        return httpx.MockTransport(self.handle)

    @staticmethod
    def basic(client_id: str, secret: str) -> str:
        import base64
        return "Basic " + base64.b64encode(f"{client_id}:{secret}".encode()).decode()

    # Mastodon: die Website registriert ihre App je Instanz; Token und verify_credentials wie bei jeder Instanz.
    def mastodon(self, request: httpx.Request, url: str, form: dict) -> httpx.Response:
        if url.endswith("/api/v1/apps"):
            assert form.get("redirect_uris") == "http://localhost:3000/api/platform-links/mastodon/callback" and form.get("scopes") == "read:accounts"
            self.mastodon_registrations += 1
            return httpx.Response(200, json={"id": "1", "client_id": "masto-app", "client_secret": "masto-geheim"})
        if url.endswith("/oauth/token"):
            ok = form.get("client_id") == "masto-app" and form.get("client_secret") == "masto-geheim" and form.get("code") == "gut"
            return httpx.Response(200, json={"access_token": "masto-token"}) if ok else httpx.Response(401, json={"error": "invalid_client"})
        if url.endswith("/api/v1/accounts/verify_credentials"):
            assert request.headers.get("Authorization") == "Bearer masto-token"
            return httpx.Response(200, json={"id": "108", "username": "paula", "acct": "paula", "display_name": "Paula im Fediverse"})
        return httpx.Response(404, json={"error": "unbekannt"})

    # Bluesky: Handle → DID → PDS → Authorization Server; PAR und Token verlangen einen DPoP-Nachweis (mit Nonce).
    def dpop_ok(self, request: httpx.Request, url: str, *, nonce: str | None) -> bool:
        proof = request.headers.get("DPoP") or ""
        header = jwt.get_unverified_header(proof)
        assert header.get("typ") == "dpop+jwt" and header.get("alg") == "ES256" and header.get("jwk")
        claims = jwt.decode(proof, jwt.PyJWK(header["jwk"], algorithm="ES256").key, algorithms=["ES256"])
        assert claims["htm"] == "POST" and claims["htu"] == url and claims["jti"]
        self.dpop_thumbprints.add(json.dumps(header["jwk"], sort_keys=True))
        return nonce is None or claims.get("nonce") == nonce

    def bluesky(self, request: httpx.Request, url: str, form: dict) -> httpx.Response:
        params = dict(request.url.params)
        if url.endswith("/com.atproto.identity.resolveHandle"):
            return httpx.Response(200, json={"did": "did:plc:paula123"}) if params.get("handle") == "paula.lionsquad-test.at" else httpx.Response(400, json={"error": "InvalidRequest"})
        if url == "https://plc.directory/did:plc:paula123":
            return httpx.Response(200, json={"id": "did:plc:paula123", "alsoKnownAs": ["at://paula.lionsquad-test.at"],
                                             "service": [{"id": "#atproto_pds", "type": "AtprotoPersonalDataServer", "serviceEndpoint": "https://pds.lionsquad-test.at"}]})
        if url == "https://pds.lionsquad-test.at/.well-known/oauth-protected-resource":
            return httpx.Response(200, json={"resource": "https://pds.lionsquad-test.at", "authorization_servers": ["https://auth.lionsquad-test.at"]})
        if url == "https://auth.lionsquad-test.at/.well-known/oauth-authorization-server":
            return httpx.Response(200, json={"issuer": "https://auth.lionsquad-test.at", "pushed_authorization_request_endpoint": "https://auth.lionsquad-test.at/oauth/par",
                                             "authorization_endpoint": "https://auth.lionsquad-test.at/oauth/authorize", "token_endpoint": "https://auth.lionsquad-test.at/oauth/token"})
        if url == "https://auth.lionsquad-test.at/oauth/par":
            if not self.dpop_ok(request, url, nonce="server-nonce-1" if self.bluesky_nonce_seen else None) or not self.bluesky_nonce_seen:
                self.bluesky_nonce_seen = True
                return httpx.Response(400, json={"error": "use_dpop_nonce"}, headers={"DPoP-Nonce": "server-nonce-1"})
            assert form.get("client_id") == "http://localhost:3000/api/platform-links/bluesky/client-metadata.json" and form.get("scope") == "atproto"
            assert form.get("code_challenge_method") == "S256" and form.get("code_challenge") and form.get("login_hint") == "paula.lionsquad-test.at"
            self.bluesky_challenge = form["code_challenge"]
            return httpx.Response(201, json={"request_uri": "urn:ietf:params:oauth:request_uri:abc", "expires_in": 60}, headers={"DPoP-Nonce": "server-nonce-2"})
        if url == "https://auth.lionsquad-test.at/oauth/token":
            assert self.dpop_ok(request, url, nonce="server-nonce-2")
            assert form.get("grant_type") == "authorization_code" and form.get("code") == "gut" and form.get("client_id").endswith("/client-metadata.json")
            verifier = form.get("code_verifier") or ""
            assert platform_links._pkce_challenge(verifier) == self.bluesky_challenge
            return httpx.Response(200, json={"access_token": "dpop-token", "token_type": "DPoP", "sub": "did:plc:paula123", "scope": "atproto"})
        if url.endswith("/app.bsky.actor.getProfile"):
            assert params.get("actor") == "did:plc:paula123"
            return httpx.Response(200, json={"did": "did:plc:paula123", "handle": "paula.lionsquad-test.at", "displayName": "Paula am Himmel"})
        return httpx.Response(404, json={"error": "unbekannt"})

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url).split("?")[0]
        body = request.content.decode("utf-8") if request.content else ""
        form = {k: v[0] for k, v in parse_qs(body).items()}
        self.calls.append((request.method, url, form or dict(request.url.params)))
        if url == platform_links.DISCORD_TOKEN and form.get("grant_type") == "client_credentials":
            import base64
            expected = "Basic " + base64.b64encode(b"discord-app:discord-geheim").decode()
            return httpx.Response(200, json={"access_token": "cc"}) if request.headers.get("Authorization") == expected else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.DISCORD_APP_ME:
            if request.headers.get("Authorization") != "Bot bot-token":
                return httpx.Response(401, json={"message": "401: Unauthorized"})
            return httpx.Response(200, json={"id": "discord-app", "redirect_uris": self.app_redirects})
        if url == platform_links.DISCORD_TOKEN:
            assert form.get("grant_type") == "authorization_code" and form.get("client_secret") == "discord-geheim"
            return httpx.Response(200, json={"access_token": "d-token"}) if form.get("code") == "gut" else httpx.Response(400, json={"error": "invalid_grant"})
        if url == platform_links.DISCORD_ME:
            assert request.headers.get("Authorization") == "Bearer d-token"
            return httpx.Response(200, json=self.discord_user)
        if url == platform_links.TWITCH_TOKEN:
            if form.get("grant_type") == "client_credentials":
                return httpx.Response(200, json={"access_token": "app-token"}) if form.get("client_secret") == "twitch-geheim" else httpx.Response(403, json={"message": "invalid client"})
            assert form.get("client_secret") == "twitch-geheim"
            return httpx.Response(200, json={"access_token": "t-token"})
        if url == platform_links.TWITCH_USERS:
            assert request.headers.get("Client-Id") == "twitch-app" and request.headers.get("Authorization") == "Bearer t-token"
            return httpx.Response(200, json={"data": [self.twitch_user]})
        if url == platform_links.BATTLENET_TOKEN:
            return httpx.Response(200, json={"access_token": "bn"}) if request.headers.get("Authorization") == self.basic("battlenet-app", "battlenet-geheim") else httpx.Response(401, json={"error": "unauthorized"})
        if url == platform_links.BATTLENET_USERINFO:
            return httpx.Response(200, json={"id": 4711, "battletag": "Paula#1234"})
        if url == platform_links.X_TOKEN:
            assert form.get("grant_type") == "authorization_code" and form.get("code_verifier"), "X braucht PKCE"
            return httpx.Response(200, json={"access_token": "x"}) if request.headers.get("Authorization") == self.basic("x-app", "x-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.X_APP_TOKEN:
            return httpx.Response(200, json={"access_token": "x-app"}) if request.headers.get("Authorization") == self.basic("x-app", "x-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.X_ME:
            return httpx.Response(200, json={"data": {"id": "77", "username": "paula_x", "name": "Paula"}})
        if url == platform_links.GOOGLE_TOKEN:
            return httpx.Response(200, json={"access_token": "g"}) if form.get("client_secret") == "youtube-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.YOUTUBE_CHANNELS:
            return httpx.Response(200, json={"items": [{"id": "UC1", "snippet": {"title": "Paula plays", "customUrl": "@paulaplays"}}]})
        if url == platform_links.TIKTOK_TOKEN:
            return httpx.Response(200, json={"access_token": "tt"}) if form.get("client_secret") == "tiktok-geheim" and form.get("client_key") == "tiktok-app" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.TIKTOK_USERINFO:
            return httpx.Response(200, json={"data": {"user": {"open_id": "o-1", "display_name": "Paula", "username": "paula.tt"}}})
        if url == platform_links.RIOT_TOKEN:
            return httpx.Response(200, json={"access_token": "r"}) if request.headers.get("Authorization") == self.basic("riot-app", "riot-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.RIOT_ACCOUNT_ME:
            return httpx.Response(200, json={"puuid": "p-1", "gameName": "Paula", "tagLine": "EUW"})
        if url == platform_links.MS_TOKEN:
            return httpx.Response(200, json={"access_token": "ms"}) if form.get("client_secret") == "xbox-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.XBL_AUTH:
            payload = json.loads(body)
            assert payload["Properties"]["RpsTicket"] == "d=ms"
            return httpx.Response(200, json={"Token": "xbl", "DisplayClaims": {"xui": [{"uhs": "u"}]}})
        if url == platform_links.XSTS_AUTH:
            assert json.loads(body)["Properties"]["UserTokens"] == ["xbl"]
            return httpx.Response(200, json={"Token": "xsts", "DisplayClaims": {"xui": [{"xid": "9", "gtg": "PaulaGT", "uhs": "u"}]}})
        if url == platform_links.EPIC_TOKEN:
            return httpx.Response(200, json={"access_token": "e"}) if request.headers.get("Authorization") == self.basic("epic-app", "epic-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.EPIC_USERINFO:
            return httpx.Response(200, json={"sub": "e-1", "preferred_username": "PaulaEpic"})
        if url == platform_links.FACEIT_TOKEN:
            return httpx.Response(200, json={"access_token": "f"}) if request.headers.get("Authorization") == self.basic("faceit-app", "faceit-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.FACEIT_USERINFO:
            return httpx.Response(200, json={"guid": "g-1", "nickname": "paulaf"})
        if url == platform_links.STARTGG_TOKEN:
            payload = json.loads(body)
            return httpx.Response(200, json={"access_token": "s"}) if payload.get("client_secret") == "startgg-geheim" and payload.get("scope") == "user.identity" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.STARTGG_GQL:
            assert "currentUser" in json.loads(body)["query"]
            return httpx.Response(200, json={"data": {"currentUser": {"id": 5150, "slug": "user/abc", "player": {"gamerTag": "PaulaGG"}}}})
        if url == platform_links.ROBLOX_TOKEN:
            return httpx.Response(200, json={"access_token": "rb"}) if form.get("client_secret") == "roblox-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.ROBLOX_USERINFO:
            return httpx.Response(200, json={"sub": "4242", "preferred_username": "paula_rbx", "name": "Paula"})
        if url == platform_links.OSU_TOKEN:
            if form.get("grant_type") == "client_credentials":
                return httpx.Response(200, json={"access_token": "cc"}) if form.get("client_secret") == "osu-geheim" else httpx.Response(401, json={"error": "invalid_client"})
            return httpx.Response(200, json={"access_token": "o"}) if form.get("client_secret") == "osu-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.OSU_ME:
            return httpx.Response(200, json={"id": 777, "username": "paulaosu"})
        if url == platform_links.LICHESS_TOKEN:
            assert form.get("code_verifier") and form.get("client_id") == platform_links.LICHESS_CLIENT_ID and "client_secret" not in form
            return httpx.Response(200, json={"access_token": "l"})
        if url == platform_links.LICHESS_ACCOUNT:
            return httpx.Response(200, json={"id": "paulachess", "username": "paulachess"})
        if url == platform_links.GITHUB_TOKEN:
            return httpx.Response(200, json={"access_token": "gh"}) if form.get("client_secret") == "github-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.GITHUB_USER:
            return httpx.Response(200, json={"id": 99, "login": "paula-dev", "name": "Paula"})
        if url == platform_links.KICK_TOKEN:
            if form.get("grant_type") == "client_credentials":
                return httpx.Response(200, json={"access_token": "cc"}) if form.get("client_secret") == "kick-geheim" else httpx.Response(401, json={"error": "invalid_client"})
            assert form.get("code_verifier")
            return httpx.Response(200, json={"access_token": "k"}) if form.get("client_secret") == "kick-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.KICK_USERS:
            return httpx.Response(200, json={"data": [{"user_id": 31, "name": "paulakick"}]})
        if url == platform_links.REDDIT_TOKEN:
            assert request.headers.get("User-Agent", "").startswith("lionsquad-website")
            return httpx.Response(200, json={"access_token": "rd"}) if request.headers.get("Authorization") == self.basic("reddit-app", "reddit-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.REDDIT_ME:
            return httpx.Response(200, json={"id": "t2_1", "name": "paula_r"})
        if url == platform_links.SPOTIFY_TOKEN:
            return httpx.Response(200, json={"access_token": "sp"}) if request.headers.get("Authorization") == self.basic("spotify-app", "spotify-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.SPOTIFY_ME:
            return httpx.Response(200, json={"id": "sp-1", "display_name": "Paula S."})
        if url == platform_links.THREADS_TOKEN:
            return httpx.Response(200, json={"access_token": "th", "user_id": "th-1"}) if form.get("client_secret") == "threads-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.THREADS_ME:
            return httpx.Response(200, json={"id": "th-1", "username": "paula.threads"})
        if url == platform_links.FACEBOOK_TOKEN:
            if form.get("grant_type") == "client_credentials":
                return httpx.Response(200, json={"access_token": "app|token"}) if form.get("client_secret") == "facebook-geheim" else httpx.Response(401, json={"error": "invalid_client"})
            return httpx.Response(200, json={"access_token": "fb"}) if form.get("client_secret") == "facebook-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.FACEBOOK_ME:
            return httpx.Response(200, json={"id": "fb-1", "name": "Paula Beispiel"})
        if url == platform_links.LINKEDIN_TOKEN:
            return httpx.Response(200, json={"access_token": "li"}) if form.get("client_secret") == "linkedin-geheim" else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.LINKEDIN_USERINFO:
            return httpx.Response(200, json={"sub": "li-1", "name": "Paula Beispiel", "given_name": "Paula"})
        if url == platform_links.SNAPCHAT_TOKEN:
            return httpx.Response(200, json={"access_token": "sn"}) if request.headers.get("Authorization") == self.basic("snapchat-app", "snapchat-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.SNAPCHAT_ME:
            return httpx.Response(200, json={"data": {"me": {"externalId": "sn-1", "displayName": "PaulaSnap"}}})
        if url == platform_links.PINTEREST_TOKEN:
            return httpx.Response(200, json={"access_token": "pi"}) if request.headers.get("Authorization") == self.basic("pinterest-app", "pinterest-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.PINTEREST_ME:
            return httpx.Response(200, json={"id": "pi-1", "username": "paulapins"})
        if url == platform_links.TELEGRAM_TOKEN:
            assert form.get("code_verifier") and form.get("client_id") == "telegram-app"
            if form.get("client_secret") != "telegram-geheim":
                return httpx.Response(401, json={"error": "invalid_client"})
            id_token = jwt.encode({"sub": "tg-1", "id": 4242, "name": "Paula", "preferred_username": "paula_tg", "aud": "telegram-app", "iss": "https://oauth.telegram.org"}, TELEGRAM_PEM, algorithm="RS256", headers={"kid": "tg-1"})
            return httpx.Response(200, json={"access_token": "tg", "id_token": id_token})
        if url == platform_links.TELEGRAM_JWKS:
            return httpx.Response(200, json={"keys": [telegram_jwk()]})
        if url == platform_links.WARGAMING_ACCOUNT_INFO:
            params = dict(request.url.params)
            assert params.get("application_id") == "wg-app" and params.get("access_token") == "wg-token"
            return httpx.Response(200, json={"status": "ok", "data": {"555": {"nickname": "PaulaTank"}}})
        if url == platform_links.BUNGIE_TOKEN:
            assert request.headers.get("X-API-Key") == "bungie-key"
            return httpx.Response(200, json={"access_token": "bn"}) if request.headers.get("Authorization") == self.basic("bungie-app", "bungie-geheim") else httpx.Response(401, json={"error": "invalid_client"})
        if url == platform_links.BUNGIE_MEMBERSHIPS:
            assert request.headers.get("X-API-Key") == "bungie-key"
            return httpx.Response(200, json={"Response": {"bungieNetUser": {"membershipId": "9001", "uniqueName": "Paula#1234", "displayName": "Paula"}}})
        if url.startswith("https://mastodon.lionsquad-test.at/"):
            return self.mastodon(request, url, form)
        if url in (platform_links.BLUESKY_PUBLIC_API + "/com.atproto.identity.resolveHandle", platform_links.BLUESKY_PUBLIC_API + "/app.bsky.actor.getProfile") or url.startswith(("https://plc.directory/", "https://pds.lionsquad-test.at/", "https://auth.lionsquad-test.at/")):
            return self.bluesky(request, url, form)
        if url == platform_links.STEAM_OPENID:
            assert form.get("openid.mode") == "check_authentication"
            return httpx.Response(200, text="ns:http://specs.openid.net/auth/2.0\nis_valid:true\n" if self.steam_valid else "is_valid:false\n")
        if url == platform_links.STEAM_SUMMARY:
            assert dict(request.url.params).get("key") == "steam-schluessel"
            return httpx.Response(200, json={"response": {"players": [{"steamid": "76561198000000001", "personaname": self.steam_name}]}})
        return httpx.Response(404, json={"error": "unbekannt"})


@pytest.fixture(autouse=True)
def env(monkeypatch):
    # Zur Laufzeit gelten die Import-Werte des Harness nicht mehr: Rückrufadresse und Signatur hier setzen.
    monkeypatch.setenv("JWT_SECRET", "flow-tests-secret-with-at-least-32-characters")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:3000")


@pytest.fixture
def fake(monkeypatch):
    instance = FakePlatforms()
    monkeypatch.setattr(platform_links, "_transport", instance.transport())
    monkeypatch.setattr(platform_links, "_resolves_public", lambda host: host.endswith("lionsquad-test.at"))
    return instance


MORE_APPS = {
    "battlenet_client_id": "battlenet-app", "battlenet_client_secret": "battlenet-geheim", "x_client_id": "x-app", "x_client_secret": "x-geheim",
    "youtube_client_id": "youtube-app", "youtube_client_secret": "youtube-geheim", "tiktok_client_key": "tiktok-app", "tiktok_client_secret": "tiktok-geheim",
    "riot_client_id": "riot-app", "riot_client_secret": "riot-geheim", "xbox_client_id": "xbox-app", "xbox_client_secret": "xbox-geheim",
    "epic_client_id": "epic-app", "epic_client_secret": "epic-geheim",
    "faceit_client_id": "faceit-app", "faceit_client_secret": "faceit-geheim", "startgg_client_id": "startgg-app", "startgg_client_secret": "startgg-geheim", "roblox_client_id": "roblox-app", "roblox_client_secret": "roblox-geheim", "osu_client_id": "osu-app", "osu_client_secret": "osu-geheim", "github_client_id": "github-app", "github_client_secret": "github-geheim", "kick_client_id": "kick-app", "kick_client_secret": "kick-geheim", "reddit_client_id": "reddit-app", "reddit_client_secret": "reddit-geheim", "spotify_client_id": "spotify-app", "spotify_client_secret": "spotify-geheim",
    "threads_client_id": "threads-app", "threads_client_secret": "threads-geheim", "facebook_client_id": "facebook-app", "facebook_client_secret": "facebook-geheim", "linkedin_client_id": "linkedin-app", "linkedin_client_secret": "linkedin-geheim", "snapchat_client_id": "snapchat-app", "snapchat_client_secret": "snapchat-geheim", "pinterest_client_id": "pinterest-app", "pinterest_client_secret": "pinterest-geheim", "telegram_client_id": "telegram-app", "telegram_client_secret": "telegram-geheim", "bungie_client_id": "bungie-app", "bungie_client_secret": "bungie-geheim",
    "wargaming_application_id": "wg-app", "bungie_api_key": "bungie-key",
}


async def configure(flow, **extra):
    more = {key: (encrypt_secret(value) if key.endswith(("_secret", "_api_key")) else value) for key, value in MORE_APPS.items()}
    await flow.db.settings.update_one({"id": "branding"}, {"$set": {
        "id": "branding", "discord_client_id": "discord-app", "discord_client_secret": encrypt_secret("discord-geheim"),
        "twitch_client_id": "twitch-app", "twitch_client_secret": encrypt_secret("twitch-geheim"), **more, **extra,
    }}, upsert=True)


async def person(flow, name, **fields):
    user = await flow.add_user(role="player", name=name)
    fields.setdefault("display_name", name.capitalize())
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {**fields, "privacy_public_profile": True}})
    user.update(fields)
    return user


def state_of(url: str) -> str:
    query = parse_qs(urlparse(url).query)
    if "state" in query:
        return query["state"][0]
    # Steam (OpenID) und Wargaming hängen den state an die Rückrufadresse.
    inner = query.get("openid.return_to") or query["redirect_uri"]
    return parse_qs(urlparse(inner[0]).query)["state"][0]


def target(response) -> dict:
    assert response.status_code == 302, response.text
    parsed = urlparse(response.headers["location"])
    assert parsed.path == "/profile"
    return {k: v[0] for k, v in parse_qs(parsed.query).items()}


@pytest.mark.asyncio
async def test_start_needs_a_configured_app_and_signs_the_state(flow):
    paula = await person(flow, "paula")
    flow.act_as(paula)
    overview = (await flow.get("/api/me/platform-links")).json()
    # Steam (OpenID) und Lichess (öffentlicher Client) brauchen keine App - alle anderen schon.
    assert overview["available"]["steam"] is True and overview["available"]["lichess"] is True
    assert all(value is False for key, value in overview["available"].items() if key not in ("steam", "lichess", "mastodon", "bluesky"))
    assert set(overview["available"]) == set(platform_links.PLATFORMS)
    assert overview["platforms"]["discord"]["field"] == "discord_name" and "Discord-Kennung" in overview["platforms"]["discord"]["delivers"]
    assert (await flow.post("/api/me/platform-links/discord/start")).status_code == 409
    assert (await flow.post("/api/me/platform-links/psn/start")).status_code == 404

    await configure(flow)
    url = (await flow.post("/api/me/platform-links/discord/start")).json()["url"]
    assert url.startswith("https://discord.com/oauth2/authorize?") and "scope=identify" in url
    query = parse_qs(urlparse(url).query)
    assert query["redirect_uri"] == ["http://localhost:3000/api/platform-links/discord/callback"]
    payload = jwt.decode(query["state"][0], "flow-tests-secret-with-at-least-32-characters", algorithms=["HS256"])
    assert payload["sub"] == paula["id"] and payload["plt"] == "discord" and payload["type"] == "platform_link"

    steam = (await flow.post("/api/me/platform-links/steam/start")).json()["url"]
    assert steam.startswith("https://steamcommunity.com/openid/login?") and "openid.mode=checkid_setup" in steam
    assert state_of(steam) == parse_qs(urlparse(steam).query)["openid.return_to"][0].split("state=")[1]


@pytest.mark.asyncio
async def test_discord_callback_fills_and_verifies_the_field_once_per_account(flow, fake):
    await configure(flow)
    paula = await person(flow, "paula", discord_name="tippfehler")
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/discord/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get(f"/api/platform-links/discord/callback?code=gut&state={state}")) == {"tab": "socials", "linked": "discord"}

    user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert user["discord_name"] == "paula" and user["discord_id"] == "123456789012345678" and user["platform_verified"] == {"discord": True}
    assert user["discord_link_confirm_pending"] is True, "einmal die Bestätigung in Mein Bereich (#2240)"
    link = await flow.db.platform_links.find_one({"user_id": paula["id"]}, {"_id": 0})
    assert link["platform"] == "discord" and link["external_id"] == "123456789012345678" and link["display_name"] == "Paula B."
    flow.act_as(paula)
    listing = (await flow.get("/api/me/platform-links")).json()["links"]
    assert [row["platform"] for row in listing] == ["discord"] and "external_id" not in listing[0]
    assert listing[0]["url"] == "https://discord.com/users/123456789012345678"
    public = (await flow.get(f"/api/users/public/{paula['username']}")).json()
    assert public["verified_platforms"] == ["discord"] and public["discord_name"] == "paula"
    # Verknüpfte Konten mit offizieller Adresse - Beschriftung, Anzeigename, Datum, Link; nie die Kennung als Feld.
    assert len(public["linked_accounts"]) == 1
    account = public["linked_accounts"][0]
    assert account["platform"] == "discord" and account["label"] == "Discord" and account["handle"] == "paula"
    assert account["display_name"] == "Paula B." and account["url"] == "https://discord.com/users/123456789012345678" and account["linked_at"]
    assert "external_id" not in account

    # Dasselbe Discord-Konto an einem zweiten Profil: abgelehnt.
    max_ = await person(flow, "max")
    flow.act_as(max_)
    state2 = state_of((await flow.post("/api/me/platform-links/discord/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get(f"/api/platform-links/discord/callback?code=gut&state={state2}"))["link_error"] == "taken"
    assert await flow.db.platform_links.count_documents({}) == 1

    # Nochmal verknüpfen (gleiches Konto, gleicher Nutzer): kein zweiter Eintrag.
    flow.act_as(paula)
    state3 = state_of((await flow.post("/api/me/platform-links/discord/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get(f"/api/platform-links/discord/callback?code=gut&state={state3}"))["linked"] == "discord"
    assert await flow.db.platform_links.count_documents({"user_id": paula["id"]}) == 1

    # Abgelehnt bei Discord, kaputter Code, gefälschter oder fremder state: immer eine Erklärung, nie ein Häkchen.
    # Jeder Rückruf verbraucht seinen Start (#1027) - deshalb vor jedem Versuch ein neuer Start.
    async def fresh_state() -> str:
        flow.act_as(paula)
        state = state_of((await flow.post("/api/me/platform-links/discord/start")).json()["url"])
        flow.act_as(None)
        return state

    assert target(await flow.get(f"/api/platform-links/discord/callback?error=access_denied&state={await fresh_state()}"))["link_error"] == "denied"
    failed = target(await flow.get(f"/api/platform-links/discord/callback?code=schlecht&state={await fresh_state()}"))
    # Nach außen nur der allgemeine Code - der Wortlaut der Plattform steht im Server-Log (#1027).
    assert failed == {"tab": "socials", "link_error": "exchange_failed"}
    # Einrichtungsfehler der Plattform (z. B. Rückrufadresse nicht eingetragen): der Grund kommt mit.
    mismatch = target(await flow.get(f"/api/platform-links/discord/callback?error=redirect_mismatch&error_description=Parameter+redirect_uri+does+not+match+registered+URI&state={await fresh_state()}"))
    assert mismatch == {"tab": "socials", "link_error": "platform_error"}
    assert target(await flow.get("/api/platform-links/discord/callback?code=gut&state=kaputt"))["link_error"] == "invalid"
    flow.act_as(paula)
    wrong = state_of((await flow.post("/api/me/platform-links/twitch/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get(f"/api/platform-links/discord/callback?code=gut&state={wrong}"))["link_error"] == "invalid"


@pytest.mark.asyncio
async def test_manual_edit_drops_the_check_and_unlink_keeps_the_text(flow, fake):
    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/twitch/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get(f"/api/platform-links/twitch/callback?code=gut&state={state}"))["linked"] == "twitch"
    flow.act_as(paula)
    me = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert me["twitch_handle"] == "paulaplays" and me["platform_verified"] == {"twitch": True}

    # Gleicher Wert gespeichert: Häkchen bleibt. Anderer Wert: Häkchen weg, Verknüpfung weg.
    same = await flow.put("/api/users/me", json={"twitch_handle": "paulaplays", "bio": "hi"})
    assert same.status_code == 200 and same.json()["platform_verified"] == {"twitch": True}
    changed = await flow.put("/api/users/me", json={"twitch_handle": "andererkanal"})
    assert changed.status_code == 200 and not changed.json().get("platform_verified")
    assert await flow.db.platform_links.count_documents({"user_id": paula["id"]}) == 0

    # Trennen lässt den Text stehen.
    state = state_of((await flow.post("/api/me/platform-links/twitch/start")).json()["url"])
    flow.act_as(None)
    await flow.get(f"/api/platform-links/twitch/callback?code=gut&state={state}")
    flow.act_as(paula)
    deleted = await flow.client.delete("/api/me/platform-links/twitch")
    assert deleted.json() == {"ok": True, "removed": True}
    user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert user["twitch_handle"] == "paulaplays" and not user.get("platform_verified")
    deleted = await flow.client.delete("/api/me/platform-links/twitch")
    assert deleted.json()["removed"] is False


@pytest.mark.asyncio
async def test_steam_openid_is_verified_at_steam_and_names_the_player(flow, fake):
    await configure(flow, steam_api_key=encrypt_secret("steam-schluessel"))
    paula = await person(flow, "paula")
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/steam/start")).json()["url"])
    flow.act_as(None)
    openid = {"openid.mode": "id_res", "openid.claimed_id": "https://steamcommunity.com/openid/id/76561198000000001",
              "openid.sig": "abc", "openid.signed": "x", "state": state}
    assert target(await flow.get("/api/platform-links/steam/callback", params=openid))["linked"] == "steam"
    user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert user["steam_id"] == "76561198000000001" and user["platform_verified"] == {"steam": True}
    link = await flow.db.platform_links.find_one({"user_id": paula["id"]}, {"_id": 0})
    assert link["display_name"] == "Paula auf Steam"
    assert any(url == platform_links.STEAM_OPENID for _, url, _ in fake.calls), "die Antwort wird bei Steam gegengeprüft"

    # Steam sagt „ungültig“ oder die Adresse trägt keine SteamID: keine Verknüpfung.
    fake.steam_valid = False
    max_ = await person(flow, "max")
    flow.act_as(max_)
    state = state_of((await flow.post("/api/me/platform-links/steam/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get("/api/platform-links/steam/callback", params={**openid, "state": state}))["link_error"] == "exchange_failed"
    flow.act_as(max_)
    state = state_of((await flow.post("/api/me/platform-links/steam/start")).json()["url"])   # jeder Rückruf verbraucht seinen Start (#1027)
    flow.act_as(None)
    assert target(await flow.get("/api/platform-links/steam/callback", params={"openid.mode": "id_res", "openid.claimed_id": "https://boese.example/id/1", "state": state}))["link_error"] == "denied"
    assert await flow.db.platform_links.count_documents({"user_id": max_["id"]}) == 0


@pytest.mark.asyncio
async def test_settings_hide_the_secrets_and_export_and_anonymize_carry_the_links(flow, fake):
    chef = await flow.add_user(role="superadmin", name="chef")
    flow.act_as(chef)
    saved = await flow.put("/api/settings/branding", json={"discord_client_id": "discord-app", "discord_client_secret": "discord-geheim", "steam_api_key": "steam-schluessel"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["discord_client_secret_masked"] == "********" and "discord_client_secret" not in saved.json()
    assert saved.json()["steam_api_key_masked"] == "********" and "steam_api_key" not in saved.json()
    stored = await flow.db.settings.find_one({"id": "branding"}, {"_id": 0})
    assert stored["discord_client_secret"] != "discord-geheim" and stored["steam_api_key"] != "steam-schluessel"
    # Leer gelassen heißt behalten; der Lösch-Haken entfernt.
    kept = await flow.put("/api/settings/branding", json={"discord_client_id": "discord-app-2", "discord_client_secret": ""})
    assert kept.json()["discord_client_secret_masked"] == "********"
    cleared = await flow.put("/api/settings/branding", json={"clear_steam_api_key": True})
    assert "steam_api_key_masked" not in cleared.json()

    await flow.db.settings.update_one({"id": "branding"}, {"$set": {"twitch_client_id": "twitch-app", "twitch_client_secret": encrypt_secret("twitch-geheim")}})
    paula = await person(flow, "paula")
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/discord/start")).json()["url"])
    flow.act_as(None)
    await flow.get(f"/api/platform-links/discord/callback?code=gut&state={state}")
    flow.act_as(paula)
    export = (await flow.get("/api/dsgvo/export-my-data")).json()
    assert [row["platform"] for row in export["platform_links"]] == ["discord"]
    assert (await flow.post("/api/dsgvo/anonymize-me")).status_code == 200
    assert await flow.db.platform_links.count_documents({"user_id": paula["id"]}) == 0
    user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert "platform_verified" not in user and "discord_name" not in user and "discord_id" not in user


@pytest.mark.asyncio
async def test_admin_check_names_what_is_missing(flow, fake):
    """„Discord prüfen“ im Admin: Client ID/Secret, Zugehörigkeit zur Bot-App und Rückrufadresse - je mit Ergebnis."""
    chef = await flow.add_user(role="superadmin", name="chef")
    paula = await person(flow, "paula")
    flow.act_as(paula)
    assert (await flow.post("/api/settings/platform-links/discord/check")).status_code == 403

    flow.act_as(chef)
    missing = (await flow.post("/api/settings/platform-links/discord/check")).json()
    assert missing["ok"] is False and missing["checks"][0]["key"] == "credentials" and missing["checks"][0]["state"] == "fail"
    assert missing["redirect_uri"] == "http://localhost:3000/api/platform-links/discord/callback"

    await configure(flow)
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"id": "discord", "bot_token": encrypt_secret("bot-token")}}, upsert=True)
    good = (await flow.post("/api/settings/platform-links/discord/check")).json()
    assert good["ok"] is True and [c["state"] for c in good["checks"]] == ["ok", "ok", "ok"]

    fake.app_redirects = ["https://falsch.example/callback"]
    bad_redirect = (await flow.post("/api/settings/platform-links/discord/check")).json()
    assert bad_redirect["ok"] is False and bad_redirect["checks"][-1]["key"] == "redirect" and "OAuth2 → Redirects" in bad_redirect["checks"][-1]["text"]

    await configure(flow, discord_client_secret=encrypt_secret("falsch"))
    bad_secret = (await flow.post("/api/settings/platform-links/discord/check")).json()
    assert bad_secret["checks"][0]["state"] == "fail" and "invalid_client" in bad_secret["checks"][0]["text"]

    twitch = (await flow.post("/api/settings/platform-links/twitch/check")).json()
    assert twitch["ok"] is True and twitch["checks"][0]["state"] == "ok" and twitch["checks"][1]["state"] == "warn" and "OAuth Redirect URLs" in twitch["checks"][1]["text"]
    steam = (await flow.post("/api/settings/platform-links/steam/check")).json()
    assert steam["ok"] is True and steam["checks"][1]["state"] == "warn"
    assert await flow.db.audit_logs.count_documents({"action": "platform_link.checked"}) == 6


EXPECTED_LINKS = {
    "battlenet": ("Paula#1234", "battlenet_id", ""),
    "x": ("paula_x", "x_handle", "https://x.com/paula_x"),
    "youtube": ("paulaplays", "youtube_handle", "https://www.youtube.com/@paulaplays"),
    "tiktok": ("paula.tt", "tiktok_handle", "https://www.tiktok.com/@paula.tt"),
    "riot": ("Paula#EUW", "riot_id", ""),
    "xbox": ("PaulaGT", "xbox_id", "https://www.xbox.com/play/user/PaulaGT"),
    "epic": ("PaulaEpic", "epic_id", ""),
    # Welle 1 (#547)
    "faceit": ("paulaf", "faceit_handle", "https://www.faceit.com/en/players/paulaf"),
    "startgg": ("PaulaGG", "startgg_handle", ""),
    "roblox": ("paula_rbx", "roblox_handle", "https://www.roblox.com/users/4242/profile"),
    "osu": ("paulaosu", "osu_handle", "https://osu.ppy.sh/users/777"),
    "lichess": ("paulachess", "lichess_handle", "https://lichess.org/@/paulachess"),
    "github": ("paula-dev", "github_handle", "https://github.com/paula-dev"),
    "kick": ("paulakick", "kick_handle", "https://kick.com/paulakick"),
    "reddit": ("paula_r", "reddit_handle", "https://www.reddit.com/user/paula_r"),
    "spotify": ("Paula S.", "spotify_handle", "https://open.spotify.com/user/sp-1"),
    # Welle 2 (#547)
    "threads": ("paula.threads", "threads_handle", "https://www.threads.com/@paula.threads"),
    "facebook": ("Paula Beispiel", "facebook_handle", "https://www.facebook.com/fb-1"),
    "linkedin": ("Paula Beispiel", "linkedin_handle", ""),
    "snapchat": ("PaulaSnap", "snapchat_handle", ""),
    "pinterest": ("paulapins", "pinterest_handle", "https://www.pinterest.com/paulapins/"),
    "telegram": ("paula_tg", "telegram_handle", "https://t.me/paula_tg"),
    "wargaming": ("PaulaTank", "wargaming_handle", ""),
    "bungie": ("Paula#1234", "bungie_handle", "https://www.bungie.net/7/en/User/Profile/254/9001"),
}
# Wie die Plattform zurückruft: OAuth-Code oder (Wargaming) die Antwort mit Token und Konto.
CALLBACK_QUERY = {"wargaming": "status=ok&access_token=wg-token&nickname=PaulaTank&account_id=555&expires_at=1"}

TELEGRAM_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TELEGRAM_PEM = TELEGRAM_KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def telegram_jwk() -> dict:
    numbers = TELEGRAM_KEY.public_key().public_numbers()

    def b64(value: int) -> str:
        import base64
        raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    return {"kty": "RSA", "kid": "tg-1", "use": "sig", "alg": "RS256", "n": b64(numbers.n), "e": b64(numbers.e)}


@pytest.mark.asyncio
async def test_every_oauth_platform_fills_its_field_and_verifies(flow, fake):
    """Battle.net, X (mit PKCE), YouTube, TikTok, Riot, Xbox (drei Schritte) und Epic: Start, Rückruf, Feld, Häkchen, offizielle Adresse."""
    await configure(flow)
    paula = await person(flow, "paula")
    for platform, (handle, field, url) in EXPECTED_LINKS.items():
        flow.act_as(paula)
        start = (await flow.post(f"/api/me/platform-links/{platform}/start")).json()["url"]
        if platform in ("x", "kick", "lichess", "telegram"):
            assert "code_challenge=" in start and "code_challenge_method=S256" in start
        if platform == "wargaming":
            assert start.startswith(platform_links.WARGAMING_LOGIN) and "application_id=wg-app" in start
        if platform == "lichess":
            assert f"client_id={platform_links.LICHESS_CLIENT_ID}" in start
        state = state_of(start)
        flow.act_as(None)
        landed = target(await flow.get(f"/api/platform-links/{platform}/callback?{CALLBACK_QUERY.get(platform, 'code=gut')}&state={state}"))
        assert landed == {"tab": "socials", "linked": platform}, (platform, landed)
        user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
        assert user[field] == handle and user["platform_verified"][platform] is True, platform
    flow.act_as(paula)
    listing = {row["platform"]: row for row in (await flow.get("/api/me/platform-links")).json()["links"]}
    assert set(listing) == set(EXPECTED_LINKS) and all("external_id" not in row for row in listing.values())
    for platform, (_handle, _field, url) in EXPECTED_LINKS.items():
        assert listing[platform]["url"] == url, platform
    public = (await flow.get(f"/api/users/public/{paula['username']}")).json()
    assert set(public["verified_platforms"]) == set(EXPECTED_LINKS)
    accounts = {row["platform"]: row for row in public["linked_accounts"]}
    assert accounts["xbox"]["display_name"] == "PaulaGT" and accounts["riot"]["handle"] == "Paula#EUW" and accounts["youtube"]["url"] == "https://www.youtube.com/@paulaplays"
    assert accounts["telegram"]["display_name"] == "Paula" and accounts["bungie"]["display_name"] == "Paula" and accounts["wargaming"]["handle"] == "PaulaTank"

    # Von Hand geändert: das Häkchen fällt - auch bei den neuen Plattformen.
    flow.act_as(paula)
    assert (await flow.patch("/api/users/me", json={"x_handle": "anders"})).status_code == 200
    assert "x" not in (await flow.get(f"/api/users/public/{paula['username']}")).json()["verified_platforms"]

    # Falsches Secret: die Prüfung im Admin sagt es; die Verknüpfung scheitert sauber.
    chef = await flow.add_user(role="superadmin", name="chef")
    flow.act_as(chef)
    good = (await flow.post("/api/settings/platform-links/battlenet/check")).json()
    assert good["checks"][0]["state"] == "ok" and good["checks"][1]["key"] == "redirect"
    riot = (await flow.post("/api/settings/platform-links/riot/check")).json()
    assert riot["checks"][0]["state"] == "warn" and "echten Verknüpfung" in riot["checks"][0]["text"]
    lichess = (await flow.post("/api/settings/platform-links/lichess/check")).json()
    assert lichess["ok"] is True and "keine App" in lichess["checks"][0]["text"]
    osu = (await flow.post("/api/settings/platform-links/osu/check")).json()
    assert osu["checks"][0]["state"] == "ok"
    wargaming = (await flow.post("/api/settings/platform-links/wargaming/check")).json()
    assert wargaming["ok"] is True and wargaming["checks"][0]["state"] == "warn" and "Application ID" in wargaming["checks"][0]["text"]
    await configure(flow, bungie_api_key="")
    bungie = (await flow.post("/api/settings/platform-links/bungie/check")).json()
    assert bungie["ok"] is False and bungie["checks"][0]["key"] == "api_key"
    await configure(flow)
    await configure(flow, epic_client_secret=encrypt_secret("falsch"))
    bad = (await flow.post("/api/settings/platform-links/epic/check")).json()
    assert bad["ok"] is False and bad["checks"][0]["state"] == "fail"
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/epic/start")).json()["url"])
    flow.act_as(None)
    failed = target(await flow.get(f"/api/platform-links/epic/callback?code=gut&state={state}"))
    assert failed == {"tab": "socials", "link_error": "exchange_failed"}

    # Die Datenschutzerklärung nennt jede eingerichtete Plattform - auch die mit zusätzlichem API Key (Bungie)
    # und die ohne Secret (Wargaming); die Projektion in privacy_facts muss diese Felder mitlesen.
    named = {row["key"] for row in (await flow.get("/api/settings/public")).json()["privacy_facts"]["platforms"]}
    assert {"bungie", "wargaming", "lichess", "telegram"} <= named


@pytest.mark.asyncio
async def test_the_club_can_switch_platforms_off_and_they_disappear_everywhere(flow, fake):
    """#558: abgehakt heißt nirgends - eigene Liste, Start, öffentliches Profil, Datenschutz, Übersicht;
    wieder anhaken bringt Name und Häkchen zurück, denn gelöscht wurde nichts."""
    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/twitch/start")).json()["url"])
    flow.act_as(None)
    assert target(await flow.get(f"/api/platform-links/twitch/callback?code=gut&state={state}"))["linked"] == "twitch"
    flow.act_as(paula)
    assert (await flow.patch("/api/users/me", json={"psn_id": "Paula998"})).status_code == 200

    chef = await flow.add_user(role="superadmin", name="chef")
    flow.act_as(chef)
    bad = await flow.put("/api/settings/branding", json={"disabled_platforms": ["twitch", "nope"]})
    assert bad.status_code == 400 and "nope" in bad.json()["detail"]
    assert (await flow.put("/api/settings/branding", json={"disabled_platforms": ["twitch", "psn"]})).status_code == 200
    overview = (await flow.get("/api/settings/integrations/overview")).json()
    twitch_row = next(row for row in overview["items"] if row["key"] == "twitch")
    assert twitch_row["state"] == "off" and "abgeschaltet" in twitch_row["detail"]
    catalog = {row["key"]: row for row in overview["platforms"]}
    assert catalog["twitch"]["enabled"] is False and catalog["psn"] == {"key": "psn", "label": "PlayStation Network", "field": "psn_id", "group": "game", "linkable": False, "enabled": False}
    assert catalog["discord"]["enabled"] is True and catalog["discord"]["group"] == "social"
    assert (await flow.get("/api/settings/public")).json()["disabled_platforms"] == ["psn", "twitch"]

    flow.act_as(paula)
    mine = (await flow.get("/api/me/platform-links")).json()
    assert mine["disabled"] == ["psn", "twitch"] and mine["available"]["twitch"] is False
    assert "twitch" not in {row["platform"] for row in mine["links"]}
    start = await flow.post("/api/me/platform-links/twitch/start")
    assert start.status_code == 409 and "abgeschaltet" in start.json()["detail"]
    flow.act_as(None)
    public = (await flow.get(f"/api/users/public/{paula['username']}")).json()
    assert public["twitch_handle"] is None and public["psn_id"] is None and "twitch" not in public["verified_platforms"]
    assert all(row["platform"] != "twitch" for row in public["linked_accounts"])
    facts = (await flow.get("/api/settings/public")).json()["privacy_facts"]
    assert "twitch" not in {row["key"] for row in facts["platforms"]} and "discord" in {row["key"] for row in facts["platforms"]}

    # Wieder anhaken: nichts war gelöscht.
    flow.act_as(chef)
    assert (await flow.put("/api/settings/branding", json={"disabled_platforms": []})).status_code == 200
    flow.act_as(None)
    public = (await flow.get(f"/api/users/public/{paula['username']}")).json()
    assert public["twitch_handle"] and public["psn_id"] == "Paula998" and "twitch" in public["verified_platforms"]


@pytest.mark.asyncio
async def test_mastodon_registers_per_instance_and_bluesky_runs_par_with_dpop(flow, fake):
    """#547 Welle 3: Mastodon - Instanz eintippen, die Website registriert ihre App dort einmal und nutzt sie
    danach; Bluesky - Handle → DID → PDS → Authorization Server, PAR und Token mit DPoP-Nachweis und Nonce,
    PKCE, Identität aus sub + Profil. Beide ohne App im Admin, beide mit Sitzung zum state."""
    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)
    listing = (await flow.get("/api/me/platform-links")).json()
    assert listing["available"]["mastodon"] is True and listing["platforms"]["mastodon"]["input"]["required"] is True
    assert listing["platforms"]["bluesky"]["input"]["required"] is False and listing["platforms"]["discord"]["input"] is None
    assert (await flow.post("/api/me/platform-links/mastodon/start")).status_code == 400   # Instanz fehlt
    assert (await flow.post("/api/me/platform-links/mastodon/start", json={"input": "localhost"})).status_code == 400
    assert (await flow.post("/api/me/platform-links/mastodon/start", json={"input": "intern.lionsquad.example"})).status_code == 400  # löst nicht öffentlich auf

    start = (await flow.post("/api/me/platform-links/mastodon/start", json={"input": "@paula@Mastodon.lionsquad-test.at"})).json()["url"]
    assert start.startswith("https://mastodon.lionsquad-test.at/oauth/authorize?") and "client_id=masto-app" in start and "scope=read%3Aaccounts" in start
    assert fake.mastodon_registrations == 1
    stored = await flow.db.mastodon_apps.find_one({"instance": "mastodon.lionsquad-test.at"}, {"_id": 0})
    assert stored["client_id"] == "masto-app" and stored["client_secret"] != "masto-geheim"
    state = state_of(start)
    flow.act_as(None)
    landed = target(await flow.get(f"/api/platform-links/mastodon/callback?code=gut&state={state}"))
    assert landed == {"tab": "socials", "linked": "mastodon"}, landed
    user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert user["mastodon_handle"] == "paula@mastodon.lionsquad-test.at" and user["platform_verified"]["mastodon"] is True
    assert await flow.db.platform_link_sessions.count_documents({}) == 0   # Sitzung einmal gelesen, dann weg
    flow.act_as(paula)
    rows = {row["platform"]: row for row in (await flow.get("/api/me/platform-links")).json()["links"]}
    assert rows["mastodon"]["url"] == "https://mastodon.lionsquad-test.at/@paula" and rows["mastodon"]["display_name"] == "Paula im Fediverse"
    # Zweiter Start bei derselben Instanz: keine neue Registrierung.
    (await flow.post("/api/me/platform-links/mastodon/start", json={"input": "mastodon.lionsquad-test.at"})).json()["url"]
    assert fake.mastodon_registrations == 1

    # Bluesky: Client-Metadaten öffentlich, Start mit Handle, PAR mit Nonce-Tanz, Token mit DPoP + PKCE.
    flow.act_as(None)
    metadata = (await flow.get("/api/platform-links/bluesky/client-metadata.json")).json()
    assert metadata["client_id"] == "http://localhost:3000/api/platform-links/bluesky/client-metadata.json"
    assert metadata["redirect_uris"] == ["http://localhost:3000/api/platform-links/bluesky/callback"] and metadata["dpop_bound_access_tokens"] is True
    flow.act_as(paula)
    assert (await flow.post("/api/me/platform-links/bluesky/start", json={"input": "nicht bekannt"})).status_code == 400
    unknown = await flow.post("/api/me/platform-links/bluesky/start", json={"input": "@fremd.lionsquad-test.at"})
    assert unknown.status_code == 400 and "nicht bekannt" in unknown.json()["detail"]
    start = (await flow.post("/api/me/platform-links/bluesky/start", json={"input": "https://bsky.app/profile/paula.lionsquad-test.at"})).json()["url"]
    assert start.startswith("https://auth.lionsquad-test.at/oauth/authorize?") and "request_uri=urn%3Aietf%3Aparams%3Aoauth%3Arequest_uri%3Aabc" in start
    assert "client_id=http%3A%2F%2Flocalhost%3A3000%2Fapi%2Fplatform-links%2Fbluesky%2Fclient-metadata.json" in start
    session = await flow.db.platform_link_sessions.find_one({"platform": "bluesky"}, {"_id": 0})
    assert session["data"]["issuer"] == "https://auth.lionsquad-test.at" and session["data"]["dpop_nonce"] == "server-nonce-2"
    assert "BEGIN PRIVATE KEY" not in session["data"]["dpop_key"]   # verschlüsselt abgelegt
    signed = next(row for row in fake.calls if row[1] == "https://auth.lionsquad-test.at/oauth/par")[2]["state"]
    assert state_of(f"x?state={signed}") == signed
    flow.act_as(None)
    wrong_issuer = target(await flow.get(f"/api/platform-links/bluesky/callback?code=gut&iss=https://anderer.lionsquad-test.at&state={signed}"))
    assert wrong_issuer["link_error"] == "invalid"   # und die Sitzung ist verbraucht
    flow.act_as(paula)
    await flow.post("/api/me/platform-links/bluesky/start", json={"input": "paula.lionsquad-test.at"})
    signed = next(row for row in reversed(fake.calls) if row[1] == "https://auth.lionsquad-test.at/oauth/par")[2]["state"]
    flow.act_as(None)
    landed = target(await flow.get(f"/api/platform-links/bluesky/callback?code=gut&iss=https://auth.lionsquad-test.at/&state={signed}"))
    assert landed == {"tab": "socials", "linked": "bluesky"}, landed
    user = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert user["bluesky_handle"] == "paula.lionsquad-test.at" and user["platform_verified"]["bluesky"] is True
    assert len(fake.dpop_thumbprints) == 2   # ein Schlüsselpaar je Start, PAR und Token desselben Starts mit demselben
    public = (await flow.get(f"/api/users/public/{paula['username']}")).json()
    accounts = {row["platform"]: row for row in public["linked_accounts"]}
    assert accounts["bluesky"]["url"] == "https://bsky.app/profile/paula.lionsquad-test.at" and accounts["bluesky"]["display_name"] == "Paula am Himmel"
    assert accounts["mastodon"]["url"] == "https://mastodon.lionsquad-test.at/@paula"

    # Ohne Handle geht Bluesky über den Einstiegsserver - den kennt der Fake nicht, der Fehler ist sauber.
    flow.act_as(paula)
    entry = await flow.post("/api/me/platform-links/bluesky/start")
    assert entry.status_code == 502 and "Bluesky" in entry.json()["detail"]
    chef = await flow.add_user(role="superadmin", name="chef")
    flow.act_as(chef)
    for key in ("mastodon", "bluesky"):
        check = (await flow.post(f"/api/settings/platform-links/{key}/check")).json()
        assert check["ok"] is True and "keine" in check["checks"][0]["text"]


@pytest.mark.asyncio
async def test_a_reason_with_line_breaks_stays_one_log_line(flow, fake, caplog):
    """#1408: Der Grund der Plattform steht in der Rückrufadresse - wer sie selbst aufruft, kann Zeilenumbrüche
    hineinschreiben. Im Protokoll darf daraus keine zweite, erfundene Zeile werden."""
    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)
    state = state_of((await flow.post("/api/me/platform-links/discord/start")).json()["url"])
    flow.act_as(None)
    caplog.set_level("WARNING", logger="tls.platform_links")
    reason = "kaputt\r\n2026-10-08 12:00:00 WARNING [auth] erfundene Zeile"
    landed = target(await flow.get("/api/platform-links/discord/callback", params={"error": "redirect_mismatch", "error_description": reason, "state": state}))
    assert landed["link_error"] == "platform_error"
    logged = [record.getMessage() for record in caplog.records if "Rückruf fehlgeschlagen" in record.getMessage()]
    assert len(logged) == 1 and "erfundene Zeile" in logged[0]
    assert "\r" not in logged[0] and "\n" not in logged[0]


# ---------------------------------------------------------------- #1027: Verknüpfen gehört zur Sitzung, die es gestartet hat

FLOW_COOKIE = "tls_link_flow"


def other_browser():
    """Ein zweiter Browser: dieselbe Anwendung, aber ein eigener, leerer Cookie-Speicher."""
    from httpx import ASGITransport, AsyncClient
    from flow_harness import load_application
    return AsyncClient(transport=ASGITransport(app=load_application()[1].app), base_url="http://testserver")


def flow_cookie_line(response) -> str:
    return next(line for line in response.headers.get_list("set-cookie") if line.startswith(f"{FLOW_COOKIE}_"))


def flow_cookie(response) -> tuple[str, str]:
    name, value = flow_cookie_line(response).split(";", 1)[0].split("=", 1)
    return name, value


async def start_link(client, platform: str) -> tuple[str, str, str]:
    """Start in diesem Browser: die Rückrufadresse, wie die Plattform sie aufriefe, und Name und Wert des Cookies."""
    started = await client.post(f"/api/me/platform-links/{platform}/start")
    assert started.status_code == 200, started.text
    name, value = flow_cookie(started)
    return f"/api/platform-links/{platform}/callback?code=gut&state={state_of(started.json()['url'])}", name, value


def token_calls(fake, platform_url: str) -> int:
    return sum(1 for _method, url, _form in fake.calls if url == platform_url)


async def linked_audits(flow) -> int:
    return await flow.db.audit_logs.count_documents({"action": "platform_link.linked"})


def outcome(response) -> str:
    landed = target(response)
    return landed.get("linked") or landed["link_error"]


@pytest.mark.asyncio
async def test_a_link_flow_counts_once_and_only_in_the_browser_that_started_it(flow, fake):
    """#1027: Der Start setzt ein kurzlebiges Cookie und merkt sich den Ablauf auf dem Server. Der Rückruf zählt nur
    in dem Browser, der gestartet hat - und nur einmal."""
    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)
    started = await flow.post("/api/me/platform-links/discord/start")
    line = flow_cookie_line(started).lower()
    assert "httponly" in line and "samesite=lax" in line and "max-age=600" in line
    assert "path=/api/platform-links/discord/callback" in line
    cookie_name, flow_id = flow_cookie(started)
    assert len(flow_id) >= 32
    stored = await flow.db.platform_link_flows.find_one({}, {"_id": 0})
    assert stored["user_id"] == paula["id"] and stored["platform"] == "discord" and stored["consumed"] is False and stored["expires_at"]
    assert flow_id not in json.dumps(stored, default=str), "in der Datenbank liegt nur der Hash"
    url = f"/api/platform-links/discord/callback?code=gut&state={state_of(started.json()['url'])}"
    flow.act_as(None)

    # Derselbe Rückruf in einem anderen Browser: abgewiesen, ohne Details, nichts verknüpft.
    async with other_browser() as stranger:
        assert target(await stranger.get(url)) == {"tab": "socials", "link_error": "invalid"}
    assert await flow.db.platform_links.count_documents({}) == 0
    assert token_calls(fake, platform_links.DISCORD_TOKEN) == 0, "ohne passenden Ablauf wird kein Code eingelöst"

    # Im eigenen Browser klappt es - genau einmal; das Cookie wird dabei gelöscht.
    landed = await flow.get(url)
    assert target(landed) == {"tab": "socials", "linked": "discord"}
    assert "max-age=0" in flow_cookie_line(landed).lower()
    assert (await flow.db.platform_link_flows.find_one({}, {"_id": 0}))["consumed"] is True

    # Wiederholt - ohne Cookie und mit dem alten Cookie von Hand: abgewiesen, keine zweite Einlösung.
    assert outcome(await flow.get(url)) == "invalid"
    async with other_browser() as same_cookie:
        assert outcome(await same_cookie.get(url, headers={"Cookie": f"{cookie_name}={flow_id}"})) == "invalid"
    assert token_calls(fake, platform_links.DISCORD_TOKEN) == 1 and await linked_audits(flow) == 1


@pytest.mark.asyncio
async def test_a_callback_from_someone_elses_browser_session_is_refused(flow, fake):
    """#1027: Zwei Personen starten gleichzeitig. Keiner der beiden Rückrufe zählt im Browser der anderen -
    und der eigene Ablauf bleibt davon unberührt."""
    await configure(flow)
    paula = await person(flow, "paula")
    max_ = await person(flow, "max")
    flow.act_as(paula)
    paula_url, _, _ = await start_link(flow.client, "discord")
    async with other_browser() as max_browser:
        flow.act_as(max_)
        max_url, _, _ = await start_link(max_browser, "discord")
        flow.act_as(None)
        assert outcome(await max_browser.get(paula_url)) == "invalid"
        assert outcome(await flow.get(max_url)) == "invalid"
        assert await flow.db.platform_links.count_documents({}) == 0
        assert outcome(await max_browser.get(max_url)) == "discord"
    assert [row["user_id"] for row in await flow.db.platform_links.find({}, {"_id": 0}).to_list(5)] == [max_["id"]]
    paula_now = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0})
    assert not (paula_now.get("platform_verified") or {}).get("discord")


@pytest.mark.asyncio
async def test_expired_wrong_platform_and_parallel_callbacks_do_not_link_twice(flow, fake):
    """#1027: abgelaufen, falsche Plattform, zweimal gleichzeitig - verknüpft wird höchstens einmal."""
    import asyncio
    from datetime import timedelta

    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)

    # Abgelaufen: der Ablauf auf dem Server zählt, auch wenn Cookie und state noch da sind.
    url, _, _ = await start_link(flow.client, "discord")
    await flow.db.platform_link_flows.update_many({}, {"$set": {"expires_at": platform_links.now_utc() - timedelta(seconds=1)}})
    assert outcome(await flow.get(url)) == "invalid"
    assert await flow.db.platform_links.count_documents({}) == 0

    # Falsche Plattform: state von Discord am Twitch-Rückruf, Cookie von Twitch am Discord-Rückruf.
    discord_url, discord_cookie, _ = await start_link(flow.client, "discord")
    twitch_url, _, twitch_flow = await start_link(flow.client, "twitch")
    discord_state = discord_url.split("state=", 1)[1]
    assert outcome(await flow.get(f"/api/platform-links/twitch/callback?code=gut&state={discord_state}")) == "invalid"
    async with other_browser() as crossed:
        assert outcome(await crossed.get(discord_url, headers={"Cookie": f"{discord_cookie}={twitch_flow}"})) == "invalid"
    assert await flow.db.platform_links.count_documents({}) == 0

    # Zweimal gleichzeitig derselbe Rückruf: einer verknüpft, der andere wird abgewiesen.
    before = token_calls(fake, platform_links.DISCORD_TOKEN)
    first, second = await asyncio.gather(flow.get(discord_url), flow.get(discord_url))
    assert sorted([outcome(first), outcome(second)]) == ["discord", "invalid"]
    assert token_calls(fake, platform_links.DISCORD_TOKEN) - before == 1 and await linked_audits(flow) == 1
    assert outcome(await flow.get(twitch_url)) == "twitch", "der Twitch-Ablauf daneben bleibt gültig"


def test_link_flows_expire_on_their_own_and_exist_once():
    """#1027: Abläufe räumt MongoDB selbst weg (TTL), und jeden Ablauf gibt es nur einmal."""
    import asyncio

    import database
    from mongomock_motor import AsyncMongoMockClient

    db = AsyncMongoMockClient()["link_flows"]
    original = database.get_db
    database.get_db = lambda: db
    try:
        asyncio.run(database.init_indexes())
        info = asyncio.run(db.platform_link_flows.index_information())
    finally:
        database.get_db = original
    assert any(spec.get("key") == [("expires_at", 1)] and spec.get("expireAfterSeconds") == 0 for spec in info.values())
    assert any(spec.get("key") == [("flow_hash", 1)] and spec.get("unique") for spec in info.values())


@pytest.mark.asyncio
async def test_two_starts_in_one_browser_each_count_and_leave_one_link(flow, fake, monkeypatch):
    """#1027: Zweimal hintereinander auf „Verknüpfen“ - jeder Start hat sein eigenes Cookie, der erste wird nicht
    verdrängt. Kommen beide Rückrufe gleichzeitig, bleibt trotzdem genau eine Verknüpfung je Person und Plattform."""
    import asyncio

    await configure(flow)
    paula = await person(flow, "paula")
    flow.act_as(paula)
    first_url, _, _ = await start_link(flow.client, "discord")
    second_url, _, _ = await start_link(flow.client, "discord")
    flow.act_as(None)
    assert outcome(await flow.get(first_url)) == "discord", "der erste Start gilt auch nach einem zweiten"
    assert outcome(await flow.get(second_url)) == "discord"
    assert await flow.db.platform_links.count_documents({"user_id": paula["id"], "platform": "discord"}) == 1

    # Zwei gültige Starts, beide Rückrufe gleichzeitig: beide klappen, gespeichert ist eine Zeile.
    # Die Speicher-Attrappe arbeitet jede Abfrage am Stück ab; damit sich die beiden Rückrufe wirklich überlappen
    # wie bei MongoDB, gibt jede Leseabfrage danach kurz die Kontrolle ab.
    from mongomock_motor import AsyncMongoMockCollection

    read_one = AsyncMongoMockCollection.find_one

    async def find_one_and_yield(self, *args, **kwargs):
        found = await read_one(self, *args, **kwargs)
        await asyncio.sleep(0)
        return found

    monkeypatch.setattr(AsyncMongoMockCollection, "find_one", find_one_and_yield)
    await flow.db.platform_links.delete_many({})
    flow.act_as(paula)
    urls = [(await start_link(flow.client, "twitch"))[0] for _ in range(2)]
    flow.act_as(None)
    results = await asyncio.gather(*(flow.get(url) for url in urls))
    assert [outcome(result) for result in results] == ["twitch", "twitch"]
    assert await flow.db.platform_links.count_documents({"user_id": paula["id"], "platform": "twitch"}) == 1
