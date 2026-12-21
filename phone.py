"""Expose Orbit's local server over HTTPS with Cloudflare Tunnel for phone testing.

Usage:
    python phone.py              # Start tunnel to http://127.0.0.1:5173
    python phone.py --ollama     # Expose local Ollama (11434) over HTTPS for cloud Orbit
    python phone.py --set-env    # Also update ORBIT_ORIGIN in backend/.env
"""

import argparse
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / "backend" / ".env"
TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)


def find_cloudflared() -> str | None:
    if path := shutil.which("cloudflared"):
        return path
    for candidate in (
        Path.home() / "Downloads" / "cloudflared-windows-amd64.exe",
        Path.home() / "Downloads" / "cloudflared.exe",
        Path(r"C:\Program Files\cloudflared\cloudflared.exe"),
        Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"),
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def local_up(url: str) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=2):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, urllib.error.URLError):
        return False


def update_orbit_origin(origin: str) -> None:
    if ENV_FILE.is_file():
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    else:
        lines = []
    replaced = False
    for idx, line in enumerate(lines):
        if re.match(r"^\s*ORBIT_ORIGIN\s*=", line):
            lines[idx] = f"ORBIT_ORIGIN={origin}"
            replaced = True
            break
    if not replaced:
        lines.append(f"ORBIT_ORIGIN={origin}")
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def print_setup(origin: str, updated_env: bool) -> None:
    callback = f"{origin}/api/auth/google/callback"
    print("\n" + "=" * 68)
    print(f"Phone HTTPS URL : {origin}")
    print(f"Google Callback : {callback}")
    print("=" * 68)
    if updated_env:
        print(f"\nUpdated ORBIT_ORIGIN in {ENV_FILE.relative_to(ROOT)}.")
    else:
        print("\n1. In backend/.env set:")
        print(f"   ORBIT_ORIGIN={origin}")
    print("   GOOGLE_CLIENT_ID=<your-client-id>")
    print("   GOOGLE_CLIENT_SECRET=<your-client-secret>")
    print("\n2. In Google Cloud Console -> OAuth client -> Authorized redirect URIs, add:")
    print(f"   {callback}")
    print("\n3. Restart Orbit so FastAPI loads the new origin:")
    print("   python dev.py restart")
    print("\n4. Open the Phone HTTPS URL on your phone (and Add to Home Screen for PWA).")
    print("\nPress Ctrl+C here to stop the tunnel.\n", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Expose Orbit over HTTPS using cloudflared.")
    parser.add_argument("--port", type=int, default=5173, help="Local port to tunnel (default: 5173).")
    parser.add_argument(
        "--ollama",
        action="store_true",
        help="Tunnel local Ollama (port 11434) so cloud Orbit can reach your laptop models.",
    )
    parser.add_argument(
        "--set-env",
        action="store_true",
        help="Write ORBIT_ORIGIN=<tunnel-url> into backend/.env automatically.",
    )
    args = parser.parse_args()
    if args.ollama and args.port == 5173:
        args.port = 11434

    if not 1 <= args.port <= 65535:
        sys.exit("Invalid port. Choose a port between 1 and 65535.")

    cloudflared = find_cloudflared()
    if not cloudflared:
        sys.exit(
            "cloudflared is not installed or not on PATH.\n"
            "Install it from https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/\n"
            "or run: winget install --id Cloudflare.cloudflared -e"
        )

    target = f"http://127.0.0.1:{args.port}"
    if not local_up(target):
        print(f"Warning: {target} is not responding yet. Start Orbit with 'python dev.py'.", flush=True)

    print(f"Starting Cloudflare Tunnel for {target}...", flush=True)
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
                origin = match.group(0)
                shown_url = True
                if args.ollama:
                    print("\n" + "=" * 68)
                    print(f"Laptop Ollama HTTPS URL : {origin}")
                    print("=" * 68)
                    print("\nSet this variable on Railway (orbit-web service):")
                    print(f"   ORBIT_OLLAMA_URLS={origin}")
                    print("\nPress Ctrl+C here to stop the Ollama tunnel.\n", flush=True)
                else:
                    if args.set_env:
                        update_orbit_origin(origin)
                    print_setup(origin, updated_env=args.set_env)
        process.wait()
    except KeyboardInterrupt:
        print("\nStopping Cloudflare Tunnel...", flush=True)
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
