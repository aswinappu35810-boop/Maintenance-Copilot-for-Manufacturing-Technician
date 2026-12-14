"""Home page: what the app does, in one screen.

  1. Hero: headline, subtitle, "Start diagnosing" button, floating drive picture
  2. Three feature cards that fade in one after another
  3. A stats strip with numbers read from the project's own files
"""
import streamlit as st

from utils.auth import current_user
from utils.data import project_stats
from utils.ui import hero_image_html, load_css

load_css()

# ---------------------------------------------------------------------------
# 1. Hero
# ---------------------------------------------------------------------------
text, picture = st.columns([1.15, 1], vertical_alignment="center", gap="large")
with text:
    st.markdown('<span class="pill"><span class="dot"></span>VFD fault diagnosis</span>',
                unsafe_allow_html=True)
    st.markdown('<h1 class="hero-title">Find the right repair procedure in seconds</h1>',
                unsafe_allow_html=True)
    st.markdown(
        '<p class="hero-sub">Type a fault code or describe what the drive is doing. '
        "Get the safety checks first, then the repair steps, copied word for word "
        "from the real drive manuals, with the page for every line.</p>",
        unsafe_allow_html=True,
    )
    if st.button("Start diagnosing  →", type="primary"):
        # Goes to Login once the Login page exists (next step).
        # Signed in already: straight to the Dashboard. Otherwise: Login first.
        st.switch_page("views/dashboard.py" if current_user() else "views/login.py")
with picture:
    st.markdown(hero_image_html(), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 2. Feature cards
# ---------------------------------------------------------------------------
FEATURES = [
    ("01", "Fault code or photo",
     "Type a code like 0004, describe the problem in your own words, "
     "or take a photo of the drive's display."),
    ("02", "Safety checks first",
     "Every answer starts with the manual's own safety warnings, before any repair step."),
    ("03", "Cited manual pages",
     "Each line shows the manual and page it came from. "
     "If the manuals don't cover it, the app says so."),
]
st.markdown('<div class="section-title">What it does</div>', unsafe_allow_html=True)
for column, (number, title, body), delay in zip(st.columns(3), FEATURES, (1, 2, 3)):
    column.markdown(
        f'<div class="card fade-in delay-{delay}"><div class="icon">{number}</div>'
        f"<h3>{title}</h3><p>{body}</p></div>",
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# 3. Stats strip (read from data/ and results/, never typed in by hand)
# ---------------------------------------------------------------------------
stats = project_stats()
STATS = [
    (stats["manuals"], "manuals covered"),
    (stats["fault_codes"], "fault codes indexed"),
    (stats["top3"], "right section in top 3 results"),
]
st.markdown('<div class="section-title">In numbers</div>', unsafe_allow_html=True)
for column, (value, label) in zip(st.columns(3), STATS):
    shown = "–" if value is None else value
    column.markdown(
        f'<div class="card stat fade-in delay-3"><div class="value">{shown}</div>'
        f'<div class="label">{label}</div></div>',
        unsafe_allow_html=True,
    )
st.caption("Retrieval accuracy is measured on 50 test questions (see the About page).")
