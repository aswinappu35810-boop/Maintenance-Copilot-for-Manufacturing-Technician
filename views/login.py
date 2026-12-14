"""Login page: sign in, sign up (make a new account), or continue as a guest.

The sign-in form comes from streamlit-authenticator. It checks the password
against the bcrypt hash in config.yaml, so the real password is never stored.
Sign up saves a new account there (utils/accounts.py).
Logging out also happens here (the Log out buttons send the user to this page).
"""
import time
from html import escape

import streamlit as st

from utils.accounts import create_account
from utils.auth import build_authenticator, current_user, request_logout
from utils.ui import load_css

load_css()

DASHBOARD = "views/dashboard.py"
auth = build_authenticator()

# Finish a logout asked for on another page.
if st.session_state.pop("logout_requested", False):
    if auth and st.session_state.get("authentication_status"):
        auth.logout(location="unrendered")        # clears the user and deletes the cookie
    st.session_state.update(authentication_status=None, name=None, username=None,
                            guest=False, logged_out=True)
    st.session_state.pop("go_to_dashboard", None)


def continue_as_guest():
    st.session_state["guest"] = True
    st.session_state["go_to_dashboard"] = True   # the check below then opens the Dashboard


_, middle, _ = st.columns([1, 1.3, 1])
with middle:
    st.markdown('<span class="pill"><span class="dot"></span>Maintenance Copilot</span>', unsafe_allow_html=True)

    user = current_user()
    # Just signed in (form or guest button): go straight on to the Dashboard.
    # (Saving the login cookie reloads the page once, which lands here.)
    if user and st.session_state.pop("go_to_dashboard", False):
        st.switch_page(DASHBOARD)

    # Already signed in: offer the Dashboard or logging out.
    if user:
        # escape(): the name was typed by a person on the Sign up form
        st.markdown(f'<h1 class="login-title">Hello, {escape(user)}</h1>', unsafe_allow_html=True)
        st.markdown('<p class="hero-sub">You are signed in.</p>', unsafe_allow_html=True)
        if st.button("Go to the Dashboard  →", type="primary", use_container_width=True):
            st.switch_page(DASHBOARD)
        if st.button("Log out", use_container_width=True):
            request_logout()
        st.stop()

    # Sign in / Sign up switch. With no accounts yet, start on Sign up.
    created = st.session_state.pop("account_created", None)
    if created:
        st.session_state["login_mode"] = "Sign in"   # must be set before the switch is drawn
    st.session_state.setdefault("login_mode", "Sign in" if auth else "Sign up")
    mode = st.session_state["login_mode"] or "Sign in"

    st.markdown(f'<h1 class="login-title">{mode}</h1>', unsafe_allow_html=True)
    st.markdown('<p class="hero-sub">Use your account, make a new one, or continue as a guest.</p>',
                unsafe_allow_html=True)
    st.segmented_control("Sign in or sign up", ["Sign in", "Sign up"], key="login_mode",
                         label_visibility="collapsed")
    if created:
        st.success(f"Account '{created}' created. Sign in with it now.")

    if mode == "Sign up":
        with st.form("signup_form"):
            name = st.text_input("Full name", max_chars=50)
            username = st.text_input("Username", max_chars=30)
            password = st.text_input("Password (at least 8 characters)", type="password")
            again = st.text_input("Type the password again", type="password")
            submitted = st.form_submit_button("Create account")
        if submitted:
            problem = create_account(username, name, password, again)
            if problem:
                st.error(problem)
            else:
                st.session_state["account_created"] = username.strip().lower()
                st.rerun()
    elif auth is None:
        st.info("No accounts yet. Choose **Sign up** to make the first one.")
    else:
        st.session_state["go_to_dashboard"] = True
        auth.login(location="main", key="login_form",
                   fields={"Form name": "", "Username": "Username", "Password": "Password",
                           "Login": "Sign in"})
        status = st.session_state.get("authentication_status")
        locked = st.session_state.pop("locked_minutes", None)
        if locked:
            st.error(f"Too many wrong passwords for this username. Try again in {locked} minute(s).")
        elif status is False:
            st.error("Wrong username or password.")
        elif status:
            st.session_state["logged_out"] = False
            time.sleep(0.5)   # give the browser a moment to save the "stay logged in" cookie
            st.session_state.pop("go_to_dashboard", None)
            st.switch_page(DASHBOARD)

    st.markdown('<div class="or-line"><span>or</span></div>', unsafe_allow_html=True)
    st.button("Continue as guest", use_container_width=True, on_click=continue_as_guest)
    st.caption("Guests get the same answers. No account is needed to try the app.")
