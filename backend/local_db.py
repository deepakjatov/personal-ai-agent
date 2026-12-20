"""Manage a private development PostgreSQL cluster. Never modifies an installed service."""
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import psycopg
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from psycopg import sql

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parent / ".local"
DATA = LOCAL / "postgres"
CONFIG = LOCAL / "database.env"
ADMIN = LOCAL / "postgres-admin"
PORT = 55432


def executable(name: str) -> str:
    if path := shutil.which(name):
        return path
    home = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "PostgreSQL"
    for path in sorted(home.glob(f"*/bin/{name}.exe"), reverse=True):
        return str(path)
    sys.exit("Install PostgreSQL or set DATABASE_URL and ORBIT_TOKEN_KEY in backend/.env.")


def control(*args, check=True):
    return subprocess.run([executable("pg_ctl"), "-D", str(DATA), *args],
                          stdout=subprocess.DEVNULL, check=check).returncode


def setup():
    LOCAL.mkdir(exist_ok=True)
    if not (DATA / "PG_VERSION").exists():
        if CONFIG.exists():
            sys.exit("Local database directory is missing. Restore .local/postgres before restarting.")
        if not ADMIN.exists():
            ADMIN.write_text(secrets.token_urlsafe(36) + "\n", encoding="ascii")
            ADMIN.chmod(0o600)
        subprocess.run([executable("initdb"), "-D", str(DATA), "-U", "orbit_setup",
                        "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C",
                        "--pwfile", str(ADMIN)], check=True, stdout=subprocess.DEVNULL)
    if control("status", check=False) == 0:
        if not CONFIG.exists():
            sys.exit("Orbit's PostgreSQL is running without its database.env. Restore the file.")
        print("external")
        return
    control("-l", str(LOCAL / "postgres.log"), "-o", f"-h 127.0.0.1 -p {PORT}", "-w", "start")
    try:
        if not CONFIG.exists():
            password = secrets.token_urlsafe(36)
            with psycopg.connect(host="127.0.0.1", port=PORT, dbname="postgres", user="orbit_setup",
                                 password=ADMIN.read_text().strip(), autocommit=True) as conn:
                conn.execute(sql.SQL("CREATE ROLE orbit LOGIN PASSWORD {}").format(sql.Literal(password)))
                conn.execute("CREATE DATABASE orbit OWNER orbit")
            with CONFIG.open("x", encoding="ascii") as out:
                CONFIG.chmod(0o600)
                out.write(f"DATABASE_URL=postgresql+psycopg://orbit:{password}@127.0.0.1:{PORT}/orbit\n")
                out.write(f"ORBIT_TOKEN_KEY={Fernet.generate_key().decode()}\n")
    except BaseException:
        control("-m", "fast", "-w", "stop")
        raise
    print("started")


if __name__ == "__main__":
    if sys.argv[1:] == ["stop"]:
        if DATA.exists() and control("status", check=False) == 0:
            control("-m", "fast", "-w", "stop")
    elif os.getenv("DATABASE_URL") or dotenv_values(HERE / ".env").get("DATABASE_URL"):
        print("external")
    elif sys.argv[1:] == ["status"]:
        print("online" if DATA.exists() and control("status", check=False) == 0 else "offline")
    else:
        setup()
