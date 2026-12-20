"""Start Orbit or control its launcher from another terminal. See python dev.py -h."""

import argparse
import errno
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import BinaryIO

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
PYTHON = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NEXT = FRONTEND / "node_modules/next/dist/bin/next"
WEB_URL = "http://127.0.0.1:5173/"
API_URL = "http://127.0.0.1:8000/"
OLLAMA_URL = "http://127.0.0.1:11434/"
CONTROL = ROOT / ".local"
STOP_REQUEST = CONTROL / "stop"
CHECKS = {
    "Ollama": (OLLAMA_URL + "api/version", b'"version"'),
    "FastAPI": (API_URL + "openapi.json", b"Orbit API"),
    "Next.js": (WEB_URL, b"<title>Orbit"),
}
local_http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def up(url: str, marker: bytes) -> bool:
    try:
        with local_http.open(url, timeout=1) as response:
            content = response.read(65536)
            return marker in content and (url != WEB_URL or b"/_next/" in content)
    except (OSError, urllib.error.URLError):
        return False


def claim(lock: BinaryIO) -> bool:
    """Keep a single owner for this checkout. The OS releases the lock on exit."""
    try:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as exc:
        if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            raise
        return False


def stop_child(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        # The venv Python executable forwards to another process on Windows.
        # Stop the whole tree of this live child, including any Ollama runners.
        result = subprocess.run(
            ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"], capture_output=True
        )
        if result.returncode and process.poll() is None:
            print("Could not stop the full process tree. Check python dev.py status.", file=sys.stderr)
            process.terminate()
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def start() -> None:
    node = shutil.which("node")
    if not PYTHON.exists() or not NEXT.exists() or not node:
        sys.exit("Missing project dependencies. Follow the setup instructions in README.md.")

    children: list[subprocess.Popen] = []
    db_command = [PYTHON, BACKEND / "local_db.py"]
    started_db = False

    def launch(name, command, cwd, **environment):
        if STOP_REQUEST.exists():
            return
        check_url, marker = CHECKS[name]
        if up(check_url, marker):
            print(f"Using existing {name}. Orbit will leave it running.", flush=True)
            return
        print(f"Starting {name}...", flush=True)
        process = subprocess.Popen(
            command, cwd=cwd, env={**os.environ, **environment},
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
            start_new_session=os.name != "nt",
        )
        children.append(process)
        for _ in range(100):
            if STOP_REQUEST.exists():
                return
            if process.poll() is not None:
                sys.exit(f"{name} stopped unexpectedly. Check the log above for errors or a port conflict.")
            if up(check_url, marker):
                return
            time.sleep(0.2)
        sys.exit(f"{name} took too long to start. Check {check_url}.")

    try:
        print("Checking PostgreSQL...", flush=True)
        db_result = subprocess.run([*db_command, "start"], stdout=subprocess.PIPE, text=True, check=True)
        started_db = db_result.stdout.strip() == "started"
        ollama = shutil.which("ollama")
        if ollama:
            launch("Ollama", [ollama, "serve"], ROOT, OLLAMA_HOST="127.0.0.1:11434")
        elif not up(*CHECKS["Ollama"]):
            print("Ollama was not found. Install Ollama or connect a local instance in Settings.")

        launch("FastAPI", [PYTHON, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                          "--port", "8000", "--no-access-log"], BACKEND)
        launch("Next.js", [node, NEXT, "dev", "--hostname", "127.0.0.1", "--port", "5173"], FRONTEND)
        if STOP_REQUEST.exists():
            return
        print(f"Open {WEB_URL}", flush=True)
        if not children:
            if started_db:
                print("Started PostgreSQL for the existing external services. Leaving it running.", flush=True)
                started_db = False
            else:
                print("All services are external. Stop them in the terminals that started them.")
            return
        print("Press Ctrl+C here or run 'python dev.py stop' in another terminal.", flush=True)
        while all(child.poll() is None for child in children):
            if STOP_REQUEST.exists():
                print("Stopping Orbit.")
                return
            time.sleep(0.2)
        sys.exit("A service stopped unexpectedly. Check the output above.")
    except KeyboardInterrupt:
        print("Stopping Orbit.")
    finally:
        for process in reversed(children):
            stop_child(process)
        if started_db:
            subprocess.run([*db_command, "stop"], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Control the Orbit development servers.")
    parser.add_argument("action", nargs="?", default="start", choices=("start", "stop", "restart", "status"))
    action = parser.parse_args().action
    CONTROL.mkdir(exist_ok=True)
    with (CONTROL / "dev.lock").open("a+b") as lock:
        acquired = claim(lock)
        if action == "status":
            print("Orbit launcher:", "stopped" if acquired else "running")
            if PYTHON.exists():
                db = subprocess.run([PYTHON, BACKEND / "local_db.py", "status"], capture_output=True, text=True)
                print("PostgreSQL:", db.stdout.strip() or "unknown")
            for name, check in CHECKS.items():
                print(f"{name}: {'online' if up(*check) else 'offline'}")
            return
        if not acquired:
            if action == "start":
                print(f"Orbit is already running. Open {WEB_URL}")
                print("Run 'python dev.py stop' or 'python dev.py restart' from this terminal.")
                return
            print("Requesting shutdown...", flush=True)
            STOP_REQUEST.touch()
            deadline = time.monotonic() + 30
            while not claim(lock):
                if time.monotonic() >= deadline:
                    sys.exit("Shutdown timed out. Check 'python dev.py status'.")
                time.sleep(0.1)
            print("Orbit launcher stopped.")
        elif action == "stop":
            print("Orbit launcher is already stopped.")
        STOP_REQUEST.unlink(missing_ok=True)
        if action == "stop":
            for name, check in CHECKS.items():
                if up(*check):
                    print(f"{name} is still online. Check its original terminal.")
            return
        start()


if __name__ == "__main__":
    main()
