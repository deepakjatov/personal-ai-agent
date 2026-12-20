"""Generate a persistent VAPID key once, without printing it or overwriting an existing key."""
import argparse
import os

from py_vapid import Vapid

from app.database import ROOT
from app.notifications.config import encode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", default="mailto:postmaster@localhost")
    subject = parser.parse_args().subject
    if not subject.startswith(("mailto:", "https://")) or any(c.isspace() for c in subject):
        parser.error("Use a mailto: address or HTTPS origin.")
    key = Vapid()
    key.generate_keys()
    private = encode(key.private_key.private_numbers().private_value.to_bytes(32, "big"))
    path = ROOT / ".local" / "webpush.env"
    path.parent.mkdir(exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        parser.exit(message="Keeping existing .local/webpush.env.\n")
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        output.write(f"VAPID_PRIVATE_KEY={private}\nVAPID_SUBJECT={subject}\n")
    print("Created .local/webpush.env. Keep it private and restart Orbit.")


if __name__ == "__main__":
    main()
