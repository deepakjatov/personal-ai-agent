"""Expose a local Ollama server over HTTPS for a deployed Orbit instance.

Usage:
    python start_ollama.py               # Tunnel http://127.0.0.1:11434 over HTTPS
    python start_ollama.py --port 11435  # Tunnel a custom local Ollama port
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
TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
CLOUDFLARED_INSTALL_HINT = (
    "cloudflared is not installed or not on PATH.\n"
    "Install it from https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/\n"
    "or run: winget install --id Cloudflare.cloudflared -e"
)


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


def run_tunnel(cloudflared: str, target: str) -> int:
    """Launch cloudflared and stream output until interrupted."""
    process = subprocess.Popen(
        [cloudflared, "tunnel", "--url", target],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    shown_url = False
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

    target = f"http://127.0.0.1:{args.port}"
    if not check_ollama(target):
        print(f"Warning: Ollama is not responding at {target}. Start it with 'ollama serve'.", flush=True)

    print(f"Starting Cloudflare Tunnel for Ollama ({target})...", flush=True)
    raise SystemExit(run_tunnel(cloudflared, target))


if __name__ == "__main__":
    main()
