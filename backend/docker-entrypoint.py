#!/usr/bin/env python3
"""Prepare writable runtime directories, then run the API as appuser."""
import os
import pathlib
import pwd
import stat

from runtime_config import env_flag, trusted_proxy_cidrs


APP_USER = os.environ.get("APP_USER", "appuser")
UPLOAD_DIR = pathlib.Path(os.environ.get("UPLOAD_DIR", "/app/backend/uploads"))
UPLOAD_SUBDIRS = (UPLOAD_DIR, UPLOAD_DIR / "public", UPLOAD_DIR / "documents")
DIRECTORY_MODE = 0o700
FILE_MODE = 0o600


def _log(message: str) -> None:
    print(f"[entrypoint] {message}", flush=True)


def _chown_if_needed(path: pathlib.Path, uid: int, gid: int) -> None:
    try:
        current = path.stat()
        if current.st_uid != uid or current.st_gid != gid:
            os.chown(path, uid, gid)
    except FileNotFoundError:
        return
    except OSError as exc:
        _log(f"could not chown {path}: {exc}")


def _chmod(path: pathlib.Path, mode: int) -> None:
    try:
        current_mode = stat.S_IMODE(path.stat().st_mode)
        if current_mode != mode:
            os.chmod(path, mode)
    except FileNotFoundError:
        return
    except OSError as exc:
        _log(f"could not chmod {path}: {exc}")


def prepare_upload_volume(uid: int, gid: int) -> None:
    for directory in UPLOAD_SUBDIRS:
        directory.mkdir(parents=True, exist_ok=True)

    for root, dirs, files in os.walk(UPLOAD_DIR):
        root_path = pathlib.Path(root)
        _chown_if_needed(root_path, uid, gid)
        _chmod(root_path, DIRECTORY_MODE)
        for name in dirs:
            path = root_path / name
            _chown_if_needed(path, uid, gid)
            _chmod(path, DIRECTORY_MODE)
        for name in files:
            path = root_path / name
            _chown_if_needed(path, uid, gid)
            _chmod(path, FILE_MODE)


def drop_privileges(user: pwd.struct_passwd) -> None:
    if os.getuid() != 0:
        return
    os.initgroups(user.pw_name, user.pw_gid)
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    os.environ["HOME"] = user.pw_dir


def assert_upload_writable() -> None:
    for directory in UPLOAD_SUBDIRS:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".tls-write-test"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except OSError as exc:
            raise RuntimeError(f"Upload path is not writable: {directory} ({exc})") from exc


MAX_WORKERS = 8
WORKER_HEALTHCHECK_SECONDS = 30


def resolve_worker_count() -> int:
    """Number of uvicorn workers from BACKEND_WORKERS (default 1, #1803).

    WEB_CONCURRENCY is deliberately ignored: a stray host variable must not switch on several processes. Several
    workers need the cross-process change stream, so CHANGE_EVENT_BUS=0 (emergency brake) forces one worker.
    """
    raw = os.environ.get("BACKEND_WORKERS", "").strip()
    if not raw:
        return 1
    try:
        count = int(raw)
    except ValueError:
        _log(f"BACKEND_WORKERS={raw!r} is not a number; using 1 worker")
        return 1
    if count < 1:
        _log(f"BACKEND_WORKERS={count} is below 1; using 1 worker")
        return 1
    if count > MAX_WORKERS:
        _log(f"BACKEND_WORKERS={count} is above {MAX_WORKERS}; using {MAX_WORKERS} workers")
        count = MAX_WORKERS
    if count > 1 and os.environ.get("CHANGE_EVENT_BUS", "1").strip().lower() in {"0", "false", "no", "off"}:
        _log("CHANGE_EVENT_BUS=0 needs a single process; using 1 worker")
        return 1
    return count


def build_uvicorn_args() -> list[str]:
    port = os.environ.get("PORT", "8001")
    workers = resolve_worker_count()
    args = [
        "uvicorn", "server:app", "--host", "0.0.0.0", "--port", port,
        "--workers", str(workers),
    ]
    if workers > 1:
        # Uvicorn's supervisor restarts a worker that does not answer its ping within 5 s. A busy worker (hundreds of
        # SSE streams, a CPU-bound image job) would lose all its viewers that way; give it more time.
        args.extend(["--timeout-worker-healthcheck", str(WORKER_HEALTHCHECK_SECONDS)])
    if env_flag("TRUST_PROXY_HEADERS"):
        args.extend([
            "--proxy-headers",
            "--forwarded-allow-ips",
            ",".join(trusted_proxy_cidrs()),
        ])
    else:
        args.append("--no-proxy-headers")
    return args


def main() -> None:
    try:
        user = pwd.getpwnam(APP_USER)
    except KeyError as exc:
        raise SystemExit(f"App user does not exist: {APP_USER}") from exc

    if os.getuid() == 0:
        _log(f"preparing upload volume {UPLOAD_DIR} for {APP_USER}")
        prepare_upload_volume(user.pw_uid, user.pw_gid)

    drop_privileges(user)
    assert_upload_writable()
    _log("upload volume writable; starting backend")

    os.execvp("uvicorn", build_uvicorn_args())


if __name__ == "__main__":
    main()
