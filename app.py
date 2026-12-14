"""Maintenance Copilot: the multi-page web app.

Run:  streamlit run app.py
Then open http://localhost:8501 in a browser.

This file only lists the pages and starts the one the user picked.
Each page is its own file in views/. The menu at the top left comes from
st.navigation.
"""
import streamlit as st

from utils.auth import setup_auth

st.set_page_config(page_title="Maintenance Copilot", page_icon="🔧", layout="wide")
setup_auth()   # who is using the app (see utils/auth.py)

home = st.Page("views/home.py", title="Home", icon=":material/home:", default=True)
about = st.Page("views/about.py", title="About", icon=":material/info:")
login = st.Page("views/login.py", title="Login", icon=":material/login:")
dashboard = st.Page("views/dashboard.py", title="Dashboard", icon=":material/build:")

st.navigation([home, about, login, dashboard]).run()
