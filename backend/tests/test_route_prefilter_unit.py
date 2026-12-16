"""Routen-Vorfilter (#1804): jede Anfrage landet bei genau derselben Route wie ohne Filter - nur schneller."""
import contextlib
import pathlib
import sys
import uuid

from fastapi import APIRouter, FastAPI
from fastapi import routing as fastapi_routing
from starlette.routing import Host, Match, Mount, Router

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import route_prefilter  # noqa: E402

SAMPLE = {"int": "7", "float": "1.5", "path": "a/b", "uuid": str(uuid.UUID(int=5)), "str": "x1"}
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


@contextlib.contextmanager
def prefilter(active: bool):
    """Filter ein- oder ausschalten und danach den Zustand vor dem Test wiederherstellen."""
    was_active = getattr(fastapi_routing._IncludedRouter.matches, "_tls_prefilter", False)
    route_prefilter.install() if active else route_prefilter.uninstall()
    try:
        yield
    finally:
        route_prefilter.install() if was_active else route_prefilter.uninstall()


def resolve(app, path: str, method: str = "GET", kind: str = "http", root_path: str = "", host: str = "testserver"):
    """Was ``APIRouter.app`` wählt: die erste ganz passende Route, sonst die erste ohne passende Methode."""
    scope = {"type": kind, "method": method, "path": path, "root_path": root_path, "query_string": b"",
             "headers": [(b"host", host.encode())]}
    partial = None
    for route in app.router.routes:
        match, child = route.matches(scope)
        if match == Match.NONE:
            continue
        if isinstance(route, fastapi_routing._IncludedRouter):
            match, child, route, _ = route._match(scope)
        found = (match, getattr(route, "path_format", None) or getattr(route, "path", None), id(route),
                 child.get("endpoint"), tuple(sorted((child.get("path_params") or {}).items())))
        if match == Match.FULL:
            return found
        partial = partial or found
    return partial or (Match.NONE,)


def both_ways(app, path, **kwargs):
    with prefilter(False):
        without = resolve(app, path, **kwargs)
    with prefilter(True):
        with_filter = resolve(app, path, **kwargs)
    return without, with_filter


def sample_path(path_format: str, convertors: dict) -> str:
    path = path_format
    for name, convertor in convertors.items():
        kind = next((k for k, v in fastapi_routing.routing.CONVERTOR_TYPES.items() if v is convertor), "str")
        path = path.replace("{%s}" % name, SAMPLE.get(kind, "x1"))
    return path


def effective_routes(app):
    """Jede eingebundene Route mit Pfad-Muster, auch aus verschachtelten Routern."""
    stack = [r for r in app.router.routes if isinstance(r, fastapi_routing._IncludedRouter)]
    while stack:
        included = stack.pop()
        for candidate in included.effective_candidates():
            if isinstance(candidate, fastapi_routing._IncludedRouter):
                stack.append(candidate)
                continue
            route = candidate.starlette_route or candidate
            if getattr(route, "path_format", None):
                yield route.path_format, getattr(route, "param_convertors", {}) or {}


def small_app():
    def handler():
        return {}

    inner = APIRouter()
    inner.add_api_route("/items/{item_id:int}", handler, methods=["GET"])
    inner.add_api_route("/items/neu", handler, methods=["POST"])
    outer = APIRouter()
    outer.add_api_route("/status", handler, methods=["GET"])
    outer.include_router(inner, prefix="/lager")
    other = APIRouter()
    other.add_api_route("/lager/items/{name}", handler, methods=["PUT"])
    files = APIRouter()
    files.routes.append(Mount("/dateien", app=Router()))
    hosted = APIRouter()
    hosted.routes.append(Host("admin.example.test", app=Router()))

    app = FastAPI()
    app.include_router(outer, prefix="/api")
    app.include_router(other, prefix="/api")
    app.include_router(files, prefix="/api")
    app.include_router(hosted)
    app.add_api_route("/api/", handler)
    return app, inner


def test_install_is_idempotent_and_reversible():
    with prefilter(True):
        first = fastapi_routing._IncludedRouter.matches
        assert route_prefilter.install() is True
        assert fastapi_routing._IncludedRouter.matches is first
        route_prefilter.uninstall()
        assert not getattr(fastapi_routing._IncludedRouter.matches, "_tls_prefilter", False)


def test_same_route_in_a_small_app_with_nesting_mount_and_host():
    app, _ = small_app()
    cases = ["/api/", "/api/status", "/api/status/", "/api/lager/items/7", "/api/lager/items/sieben", "/api/lager/items/neu",
             "/api/dateien/a.png", "/api/dateien", "/api/unbekannt", "/", "", "/API/status", "/api/lager", "/apix/status"]
    for path in cases:
        for method in METHODS:
            without, with_filter = both_ways(app, path, method=method)
            assert with_filter == without, (path, method)


def test_partial_match_without_the_method_stays_the_same():
    app, _ = small_app()
    without, with_filter = both_ways(app, "/api/lager/items/7", method="DELETE")
    assert without[0] == Match.PARTIAL
    assert with_filter == without


def test_root_path_and_websocket_are_handled_like_before():
    app, _ = small_app()
    for kwargs in ({"root_path": "/proxy"}, {"kind": "websocket"}):
        for path in ("/proxy/api/status", "/api/status", "/proxy/api/lager/items/7"):
            without, with_filter = both_ways(app, path, **kwargs)
            assert with_filter == without, (path, kwargs)


def test_host_routes_are_never_filtered():
    app, _ = small_app()
    hosted = [r for r in app.router.routes if isinstance(r, fastapi_routing._IncludedRouter)][-1]
    assert route_prefilter.router_prefixes(hosted) is None
    for host in ("admin.example.test", "testserver"):
        without, with_filter = both_ways(app, "/irgendwas", host=host)
        assert with_filter == without


def test_a_route_added_later_is_found():
    app, inner = small_app()
    with prefilter(True):
        assert resolve(app, "/api/lager/spaet")[0] == Match.NONE
        inner.add_api_route("/spaet", lambda: {}, methods=["GET"])
        assert resolve(app, "/api/lager/spaet")[0] == Match.FULL


def test_every_route_of_the_real_app_resolves_the_same():
    import flow_harness

    _, server, _, _ = flow_harness.load_application()
    app = server.app
    paths = {sample_path(fmt, conv) for fmt, conv in effective_routes(app)}
    assert len(paths) > 1000
    paths |= {p + "/" for p in list(paths)} | {"/", "/api", "/api/", "/api/gibt-es-nicht", "/uploads/x.png"}
    differences = []
    for path in sorted(paths):
        for method in ("GET", "POST"):
            without, with_filter = both_ways(app, path, method=method)
            if with_filter != without:
                differences.append((path, method))
    assert differences == []


def test_the_real_app_has_the_prefilter_installed():
    import flow_harness

    flow_harness.load_application()
    assert getattr(fastapi_routing._IncludedRouter.matches, "_tls_prefilter", False)
