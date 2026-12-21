"""Expose a local Ollama server over HTTPS for a deployed Orbit instance.

Usage:
    python start_ollama.py               # Tunnel http://127.0.0.1:11434 over HTTPS
    python start_ollama.py --port 11435  # Tunnel a custom local Ollama port

Named tunnel (static HTTPS URL):
    Set CLOUDFLARED_TUNNEL_TOKEN (and optionally CLOUDFLARED_TUNNEL_URL) in the
    environment or in .local/cloudflared.env (gitignored). Without a token, this
    script falls back to a temporary Cloudflare Quick Tunnel URL.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_OLLAMA_PORT = 11434
DEFAULT_ENV_FILE = Path(__file__).resolve().parent / ".local" / "cloudflared.env"
TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
CLOUDFLARED_INSTALL_HINT = (
    "cloudflared is not installed or not on PATH.\n"
    "Install it from https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/\n"
    "or run: winget install --id Cloudflare.cloudflared -e"
)


def load_env_file(path: Path) -> dict[str, str]:
    """Read simple KEY=VALUE entries from a local dotenv-style file."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def resolve_named_tunnel(env_file: Path = DEFAULT_ENV_FILE) -> tuple[str | None, str | None]:
    """Return (token, public_url) from env vars or the local gitignored env file."""
    file_values = load_env_file(env_file)
    token = os.getenv("CLOUDFLARED_TUNNEL_TOKEN") or file_values.get("CLOUDFLARED_TUNNEL_TOKEN") or None
    public_url = os.getenv("CLOUDFLARED_TUNNEL_URL") or file_values.get("CLOUDFLARED_TUNNEL_URL") or None
    if public_url:
        public_url = public_url.rstrip("/")
    return token, public_url


def find_cloudflared() -> str | None:
    """Locate the cloudflared executable on PATH or common Windows locations."""
    if path := shutil.which("cloudflared"):
        return path
    candidates = (
        Path.home() / "Downloads" / "cloudflared-windows-amd64.exe",
        Path.home() / "Downloads" / "cloudflared.exe",
        Path(r"C:\Program Files\cloudflared\cloudflared.exe"),
        Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"),
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def check_ollama(base_url: str) -> bool:
    """Return True if the local Ollama HTTP server responds."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{base_url}/api/version", timeout=2):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, urllib.error.URLError):
        return False


def print_banner(origin: str) -> None:
    """Display the tunnel URL and Railway configuration instructions."""
    print("\n" + "=" * 68)
    print(f"Ollama HTTPS URL : {origin}")
    print("=" * 68)
    print("\nConfigure your deployed Orbit backend:")
    print(f"   ORBIT_OLLAMA_URLS={origin}")
    print("\nKeep this terminal open while cloud Orbit uses your local models.")
    print("Press Ctrl+C to stop the tunnel.\n", flush=True)


def run_tunnel(
    cloudflared: str,
    target: str,
    *,
    token: str | None = None,
    public_url: str | None = None,
) -> int:
    """Launch cloudflared (named tunnel when token is set, quick tunnel otherwise)."""
    command = [cloudflared, "tunnel", "run"] if token else [cloudflared, "tunnel", "--url", target]
    env = {**os.environ, "TUNNEL_TOKEN": token} if token else None
    if token and public_url:
        print_banner(public_url)

    process = subprocess.Popen(
        command,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    shown_url = bool(token)
    try:
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            if not shown_url and (match := TUNNEL_URL_RE.search(line)):
                shown_url = True
                print_banner(match.group(0))
        return process.wait()
    except KeyboardInterrupt:
        print("\nStopping Ollama tunnel...", flush=True)
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Expose local Ollama over HTTPS for cloud Orbit.")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("OLLAMA_PORT", str(DEFAULT_OLLAMA_PORT))),
        help=f"Local Ollama port (default: {DEFAULT_OLLAMA_PORT}).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not 1 <= args.port <= 65535:
        sys.exit("Invalid port. Choose a port between 1 and 65535.")

    cloudflared = find_cloudflared()
    if not cloudflared:
        sys.exit(CLOUDFLARED_INSTALL_HINT)

    token, public_url = resolve_named_tunnel()
    target = f"http://127.0.0.1:{args.port}"
    if not check_ollama(target):
        print(f"Warning: Ollama is not responding at {target}. Start it with 'ollama serve'.", flush=True)

    if token:
        if args.port != DEFAULT_OLLAMA_PORT:
            print(
                f"Note: Named tunnel ingress is configured in Cloudflare dashboard "
                f"(--port {args.port} only applies to quick tunnels).",
                flush=True,
            )
        print("Starting named Cloudflare Tunnel for Ollama...", flush=True)
        raise SystemExit(run_tunnel(cloudflared, target, token=token, public_url=public_url))

    print(f"Starting quick Cloudflare Tunnel for Ollama ({target})...", flush=True)
    raise SystemExit(run_tunnel(cloudflared, target))


if __name__ == "__main__":
    main()
