"""Die Host-Prüfung der Ablauf-Tests (PR #2702): Wurde ``server`` vor dem Harness ohne den Testhost geladen, hält
``load_application`` mit dem Grund an - statt dass jede Anfrage des Prozesses mit 400 „Invalid host header“ scheitert.

Die App wird bis auf den letzten Fall nur nachgestellt; der lädt die echte über das Harness.
"""

import pathlib
import sys
from types import SimpleNamespace

import pytest
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import flow_harness  # noqa: E402


def loaded_with(*hosts: str) -> dict:
    """``sys.modules`` mit einem ``server``, dessen Host-Prüfung genau diese Hosts kennt."""
    host_check = Middleware(
        TrustedHostMiddleware, allowed_hosts=list(hosts), www_redirect=False
    )
    return {
        "server": SimpleNamespace(app=SimpleNamespace(user_middleware=[host_check]))
    }


def test_nothing_loaded_yet_is_fine():
    flow_harness.refuse_app_without_test_host({})


def test_loaded_with_the_test_host_is_fine():
    flow_harness.refuse_app_without_test_host(loaded_with("testserver", "localhost"))


def test_loaded_from_the_shell_environment_stops_with_the_reason():
    with pytest.raises(RuntimeError, match=r"load_application\(\)"):
        flow_harness.refuse_app_without_test_host(
            loaded_with("localhost", "127.0.0.1", "[::1]", "backend")
        )


def test_the_real_app_from_the_harness_passes():
    flow_harness.load_application()
    flow_harness.refuse_app_without_test_host()
