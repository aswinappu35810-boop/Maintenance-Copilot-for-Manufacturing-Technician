"""Saving accounts, used by the Sign up form and by add_user.py.

Accounts are kept in config.yaml with the password only as a bcrypt hash.
The secret key that signs the login cookie is in .streamlit/secrets.toml.
Both files are in .gitignore.
"""
import re
import secrets
import shutil
import threading
import tomllib
from pathlib import Path

import streamlit_authenticator as stauth
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.yaml"
EXAMPLE = ROOT / "config.example.yaml"
SECRETS = ROOT / ".streamlit" / "secrets.toml"
MIN_PASSWORD = 8
MAX_PASSWORD_BYTES = 72   # bcrypt cannot use more than this

_lock = threading.Lock()  # two people signing up at once must not overwrite each other


def load_config():
    if not CONFIG.exists():
        shutil.copy(EXAMPLE, CONFIG)
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["credentials"]["usernames"] = config["credentials"].get("usernames") or {}
    return config


def save_config(config):
    CONFIG.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def read_cookie_key():
    """The cookie key from secrets.toml, or None."""
    if not SECRETS.exists():
        return None
    return tomllib.loads(SECRETS.read_text(encoding="utf-8")).get("auth", {}).get("cookie_key")


def ensure_cookie_key():
    """Make the secret key that signs the login cookie, once."""
    if read_cookie_key():
        return
    SECRETS.parent.mkdir(exist_ok=True)
    with open(SECRETS, "a", encoding="utf-8") as file:
        file.write(f'\n[auth]\ncookie_key = "{secrets.token_hex(32)}"\n')


def create_account(username, name, password, password_again, email=""):
    """Save a new account. Returns None if it worked, else what is wrong."""
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
        return "Username: use 3 to 30 letters, numbers, dots, dashes or underscores (no spaces)."
    if len(password) < MIN_PASSWORD:
        return f"Password: use at least {MIN_PASSWORD} characters."
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return f"Password: too long (at most {MAX_PASSWORD_BYTES} characters)."
    if password != password_again:
        return "The two passwords are different."

    with _lock:
        config = load_config()
        users = config["credentials"]["usernames"]
        if username in users:
            return "That username is already taken."
        users[username] = {
            "name": name.strip()[:50] or username,
            "email": email.strip(),
            "password": stauth.Hasher.hash(password),   # only the hash is stored
        }
        ensure_cookie_key()
        save_config(config)
    return None
