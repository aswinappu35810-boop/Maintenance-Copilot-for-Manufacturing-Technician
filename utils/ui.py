"""Small helpers shared by all pages: the CSS and the hero image.
(The numbers the pages show are read in utils/data.py.)"""
import base64
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def load_css():
    """Put assets/style.css on the page. Call it at the top of every page."""
    css = (ASSETS / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def hero_image_html():
    """The drive picture for the Home page, as an <img> tag.

    Uses assets/vfd_hero.png when it exists, otherwise the line drawing
    assets/vfd_placeholder.svg. The picture is put inside the page as text
    (base64), so the floating animation in style.css can be applied to it.
    """
    png = ASSETS / "vfd_hero.png"
    if png.exists():
        path, mime = png, "image/png"
    else:
        path, mime = ASSETS / "vfd_placeholder.svg", "image/svg+xml"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return (
        '<div class="hero-visual">'
        f'<img src="data:{mime};base64,{data}" alt="A variable frequency drive">'
        '<div class="floor"></div>'
        "</div>"
    )
