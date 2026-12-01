"""Single-replica test deployment: API and workers share the mounted private volume."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path("/app/backend")


def main():
    os.umask(0o077)
    private = BACKEND / ".local"
    if private.is_symlink():
        raise RuntimeError("The private volume mount must not be a symlink.")
    private.mkdir(parents=True, exist_ok=True)
    if os.geteuid() == 0:
        os.chown(private, 10001, 10001)
        os.chmod(private, 0o700)
        credential = private / "drive-oauth.json"
        if credential.is_symlink():
            raise RuntimeError("Drive credentials must not be a symlink.")
        if credential.is_file():
            os.chown(credential, 10001, 10001)
            os.chmod(credential, 0o600)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    if not os.access(private, os.W_OK):
        raise RuntimeError("The private volume must be writable by container UID 10001.")
    # libpq and other libraries must not inherit /root after the privilege drop.
    os.environ["HOME"] = str(private)
    port = int(os.environ.get("PORT", "8000"))
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be between 1 and 65535.")
    # Schema changes use a direct connection, while serving uses the pooled URL.
    migration_env = dict(os.environ)
    if migration_env.get("DATABASE_DIRECT_URL"):
        migration_env["DATABASE_URL"] = migration_env["DATABASE_DIRECT_URL"]
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"],
        cwd=BACKEND, env=migration_env, check=True,
    )
    subprocess.run([sys.executable, "manage.py", "check", "--deploy"], cwd=BACKEND, check=True)
    commands = [
        ["gunicorn", "config.wsgi:application", "--bind", f"0.0.0.0:{port}",
         "--worker-class", "gthread", "--workers", "1", "--threads", "4",
         "--timeout", "120", "--access-logfile", "/dev/null"],
        [sys.executable, "manage.py", "run_face_worker", "--wait-for-lease"],
        [sys.executable, "manage.py", "sync_event_media"],
    ]
    children = []
    stopping = False

    def stop(_signal, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for cmd in commands:
            children.append(subprocess.Popen(cmd, cwd=BACKEND, start_new_session=True))
        next_notifications = 0.0
        while not stopping:
            if any(child.poll() is not None for child in children):
                raise RuntimeError("A required API or worker process stopped; restarting service.")
            if time.monotonic() >= next_notifications:
                try:
                    subprocess.run(
                        [sys.executable, "manage.py", "process_notifications"],
                        cwd=BACKEND, check=True, timeout=90,
                    )
                except (subprocess.SubprocessError, OSError):
                    print("Notification cycle failed; retrying next minute.", flush=True)
                next_notifications = time.monotonic() + 60
            time.sleep(1)
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in children:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == "__main__":
    main()
