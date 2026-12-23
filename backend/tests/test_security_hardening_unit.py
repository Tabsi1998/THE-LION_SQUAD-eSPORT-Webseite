"""Focused regressions for repository security-hardening packages."""
import asyncio
import logging
from pathlib import Path
import runpy
import sys
import types

import pytest
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware


def test_scheduler_failure_log_excludes_exception_payload(caplog):
    from services.scheduler import _log_task_failure

    caplog.set_level(logging.ERROR, logger="tls.scheduler")
    _log_task_failure("birthday_greetings", RuntimeError("private-user@example.test token=secret"))

    message = caplog.text
    assert "birthday_greetings" in message
    assert "RuntimeError" in message
    assert "private-user@example.test" not in message
    assert "token=secret" not in message


def test_setup_requires_preconfigured_non_placeholder_jwt(monkeypatch):
    from setup_cli import require_jwt_secret

    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="sicher gesetzt"):
        require_jwt_secret()

    monkeypatch.setenv("JWT_SECRET", "change-me-change-me-change-me-change-me")
    with pytest.raises(RuntimeError, match="sicher gesetzt"):
        require_jwt_secret()

    value = "package-two-realistic-secret-value-1234567890"
    monkeypatch.setenv("JWT_SECRET", value)
    assert require_jwt_secret() == value


def test_entrypoint_uses_owner_only_upload_permissions(monkeypatch):
    fake_pwd = types.SimpleNamespace(struct_passwd=object)
    monkeypatch.setitem(sys.modules, "pwd", fake_pwd)
    entrypoint = runpy.run_path(str(Path(__file__).resolve().parents[1] / "docker-entrypoint.py"))

    assert entrypoint["DIRECTORY_MODE"] == 0o700
    assert entrypoint["FILE_MODE"] == 0o600


def test_entrypoint_limits_forwarded_headers_to_configured_proxy_networks(monkeypatch):
    fake_pwd = types.SimpleNamespace(struct_passwd=object)
    monkeypatch.setitem(sys.modules, "pwd", fake_pwd)
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "127.0.0.1/32,172.20.0.0/24")
    entrypoint = runpy.run_path(str(Path(__file__).resolve().parents[1] / "docker-entrypoint.py"))

    args = entrypoint["build_uvicorn_args"]()
    assert "--proxy-headers" in args
    assert args[args.index("--forwarded-allow-ips") + 1] == "127.0.0.1/32,172.20.0.0/24"


def _worker_args(monkeypatch, **env) -> list[str]:
    fake_pwd = types.SimpleNamespace(struct_passwd=object)
    monkeypatch.setitem(sys.modules, "pwd", fake_pwd)
    for name in ("BACKEND_WORKERS", "WEB_CONCURRENCY", "CHANGE_EVENT_BUS"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    entrypoint = runpy.run_path(str(Path(__file__).resolve().parents[1] / "docker-entrypoint.py"))
    return entrypoint["build_uvicorn_args"]()


def _worker_arg(monkeypatch, **env) -> str:
    args = _worker_args(monkeypatch, **env)
    return args[args.index("--workers") + 1]


def test_entrypoint_defaults_to_one_worker_and_ignores_web_concurrency(monkeypatch):
    assert _worker_arg(monkeypatch) == "1"
    assert _worker_arg(monkeypatch, WEB_CONCURRENCY="4") == "1"
    assert _worker_arg(monkeypatch, BACKEND_WORKERS="") == "1"


def test_entrypoint_reads_backend_workers_with_bounds(monkeypatch):
    assert _worker_arg(monkeypatch, BACKEND_WORKERS="3") == "3"
    assert _worker_arg(monkeypatch, BACKEND_WORKERS=" 2 ") == "2"
    assert _worker_arg(monkeypatch, BACKEND_WORKERS="99") == "8"
    for bad in ("0", "-2", "viele", "2.5"):
        assert _worker_arg(monkeypatch, BACKEND_WORKERS=bad) == "1"


def test_entrypoint_relaxes_worker_healthcheck_only_with_several_workers(monkeypatch):
    single = _worker_args(monkeypatch)
    assert "--timeout-worker-healthcheck" not in single
    several = _worker_args(monkeypatch, BACKEND_WORKERS="3")
    assert several[several.index("--timeout-worker-healthcheck") + 1] == "30"


def test_entrypoint_keeps_one_worker_when_change_bus_is_off(monkeypatch):
    assert _worker_arg(monkeypatch, BACKEND_WORKERS="4", CHANGE_EVENT_BUS="0") == "1"
    assert _worker_arg(monkeypatch, BACKEND_WORKERS="4", CHANGE_EVENT_BUS="1") == "4"


def test_rate_limit_identity_ignores_unvalidated_forwarding_headers():
    from services.rate_limit import get_client_ip

    request = types.SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.99", "x-real-ip": "198.51.100.98"},
        client=types.SimpleNamespace(host="203.0.113.7"),
    )

    assert get_client_ip(request) == "203.0.113.7"


def _proxy_scope(client: str, forwarded_for: str, forwarded_proto: str = "https") -> dict:
    captured: dict = {}

    async def app(scope, receive, send):
        captured.update(scope)

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message):
        return None

    middleware = ProxyHeadersMiddleware(
        app,
        trusted_hosts="127.0.0.1/32,10.0.0.0/8",
    )
    scope = {
        "type": "http",
        "client": (client, 12345),
        "scheme": "http",
        "headers": [
            (b"x-forwarded-for", forwarded_for.encode("ascii")),
            (b"x-forwarded-proto", forwarded_proto.encode("ascii")),
        ],
    }
    asyncio.run(middleware(scope, receive, send))
    return captured


def test_proxy_chain_uses_rightmost_untrusted_client_and_ignores_spoofed_prefix():
    scope = _proxy_scope("127.0.0.1", "192.0.2.250, 198.51.100.23, 10.20.0.4")

    assert scope["client"][0] == "198.51.100.23"
    assert scope["scheme"] == "https"


def test_untrusted_direct_peer_cannot_override_client_or_scheme():
    scope = _proxy_scope("203.0.113.7", "198.51.100.23")

    assert scope["client"][0] == "203.0.113.7"
    assert scope["scheme"] == "http"


def test_internal_nginx_preserves_tls_and_sanitizes_forwarded_host():
    root = Path(__file__).resolve().parents[2]
    nginx = (root / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    route_contract = (root / "scripts" / "check-public-routes.sh").read_text(encoding="utf-8")

    assert "map $http_x_forwarded_proto $tls_forwarded_proto" in nginx
    assert "proxy_set_header X-Forwarded-Proto $scheme;" not in nginx
    # 7 Proxy-Blöcke plus der Rückfall für Uploads, die nginx nicht selbst liefert (#232).
    assert nginx.count("proxy_set_header X-Forwarded-Host $host;") == 8
    assert "if ($tls_www_redirect) {" in nginx
    assert "return 308 https://lionsquad.at$request_uri;" in nginx
    # #1018: www leitet alles weiter, nur die Datei der Android-App-Links nicht - Android folgt keiner Weiterleitung.
    block = nginx.split('map "$host$uri" $tls_www_redirect {', 1)[1].split("}", 1)[0]
    assert "default 0;" in block
    assert '"www.lionsquad.at/.well-known/assetlinks.json" 0;' in block
    assert '"~^www\\.lionsquad\\.at/" 1;' in block
    assert '"www.lionsquad.at" "308"' in route_contract


def test_internal_nginx_uses_one_nonce_based_csp_without_external_fonts():
    root = Path(__file__).resolve().parents[2]
    nginx = (root / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    css = (root / "frontend" / "src" / "index.css").read_text(encoding="utf-8")

    assert "map $request_id $tls_content_security_policy" in nginx
    assert "script-src 'self' 'nonce-$request_id'" in nginx
    assert "script-src 'self' 'unsafe-inline'" not in nginx
    # 7 Blöcke plus die zwei für Uploads von der Platte und ihren Rückfall (#232), der für die Teilen-Bilder (#1412) und der
    # für den persönlichen Kalender-Link ohne Zugriffsprotokoll (#1189). Dazu die Update-Prüfung der App (#1002): ihr Block
    # lässt das „no-store“ von /api/ weg, damit sie kurz zwischenspeicherbar ist - nginx erbt add_header dann nicht, also
    # stehen die Sicherheits-Kopfzeilen dort noch einmal. Ebenso im Block für das Mini-Spiel der 404-Seite (#3018).
    assert nginx.count("add_header Content-Security-Policy $tls_content_security_policy always;") == 14
    assert 'meta name="csp-nonce" content="$request_id"' in nginx
    assert "fonts.googleapis.com" not in css


def test_internal_nginx_caches_only_existing_hashed_assets_for_a_year():
    # #3024: ein 404 für einen alten Baustein-Namen darf nicht ein Jahr im Browser oder bei Cloudflare hängen.
    nginx = (Path(__file__).resolve().parents[2] / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    assert "map $status $tls_asset_cache_control {" in nginx
    block = nginx.split("map $status $tls_asset_cache_control {", 1)[1].split("}", 1)[0]
    assert 'default "no-store";' in block
    assert '200 "public, max-age=31536000, immutable";' in block
    assets = nginx.split("location ~* \\.(js|mjs|css|woff2?|ttf|eot|otf)$ {", 1)[1].split("}", 1)[0]
    assert "add_header Cache-Control $tls_asset_cache_control always;" in assets
    assert "immutable" not in assets
