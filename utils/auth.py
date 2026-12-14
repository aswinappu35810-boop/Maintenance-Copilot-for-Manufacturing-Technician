"""Login helpers shared by all pages.

Who is using the app is kept in st.session_state:
  authentication_status  True after a correct username + password
  name, username         that user's full name and username
  guest                  True after "Continue as guest"

Accounts live in config.yaml (passwords only as bcrypt hashes, made by
add_user.py). The key that signs the "stay logged in" cookie lives in
.streamlit/secrets.toml. Both files are in .gitignore.

The login form itself (streamlit-authenticator) is only built on the Login
page: its hidden cookie widget sends direct links to other pages back to
Home when it runs on every page. So every other page only READS the
cookie, here, with the same signed-token check the library uses.
"""
from datetime import datetime
from pathlib import Path

import jwt
import streamlit as st
import streamlit_authenticator as stauth
import yaml

from utils.accounts import read_cookie_key
from utils.login_limit import guard

CONFIG = Path(__file__).resolve().parent.parent / "config.yaml"


def _cookie_key():
    try:
        return st.secrets["auth"]["cookie_key"]
    except (KeyError, FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return read_cookie_key()   # just made by the first Sign up


def _config():
    """config.yaml, or None when no accounts are set up yet."""
    if not CONFIG.exists() or not _cookie_key():
        return None
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    return config if config["credentials"].get("usernames") else None


def setup_auth():
    """Run once at the top of app.py on every page load.

    If the browser has a valid "stay logged in" cookie (correct signature,
    not expired, user still in config.yaml), log that user back in.
    """
    st.session_state.setdefault("guest", False)
    if st.session_state.get("authentication_status") or st.session_state.get("logged_out"):
        return
    config = _config()
    if config is None:
        return
    token = st.context.cookies.get(config["cookie"]["name"])
    if not token:
        return
    try:
        data = jwt.decode(token, _cookie_key(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return                       # forged or broken cookie: ignore it
    user = config["credentials"]["usernames"].get(data.get("username"))
    if user and data.get("exp_date", 0) > datetime.now().timestamp():
        st.session_state.update(authentication_status=True, username=data["username"],
                                name=user.get("name") or data["username"])


def build_authenticator():
    """The login form object, for the Login page only (None if no accounts yet)."""
    config = _config()
    if config is None:
        return None
    authenticator = stauth.Authenticate(
        config["credentials"],
        config["cookie"]["name"],
        _cookie_key(),
        config["cookie"]["expiry_days"],
        auto_hash=False,   # config.yaml must hold hashes only; plain passwords will not work
    )
    # Lock a username after too many wrong passwords (utils/login_limit.py).
    # The library's own limit is forgotten on every page run, so it is not used.
    model = authenticator.authentication_controller.authentication_model
    model.check_credentials = guard(
        model.check_credentials,
        lambda minutes: st.session_state.update(locked_minutes=minutes),
    )
    return authenticator


def current_user():
    """The name to show for whoever is using the app, or None if nobody is."""
    if st.session_state.get("authentication_status"):
        return st.session_state.get("name") or st.session_state.get("username")
    if st.session_state.get("guest"):
        return "Guest"
    return None


def request_logout():
    """Log out button: the Login page finishes it (it deletes the cookie there)."""
    st.session_state["logout_requested"] = True
    st.switch_page("views/login.py")


def require_login():
    """Put this at the top of a page that needs a user: sends others to Login."""
    if current_user() is None:
        st.switch_page("views/login.py")
