"""Dashboard page: the Maintenance Copilot itself.

A technician picks the drive, types a fault code or describes the problem
(or reads it from a photo), and gets three cards:
  1. Safety checks   do these first (yellow card)
  2. Repair steps    numbered
  3. Source          manual, page and how well each section matched
Every line is copied word for word from the manuals by answer.py; this page
only shows it. If nothing matches: "Not found in the manuals. Please ask
your supervisor." Without an API key the app runs in "search only" mode and
shows the matching manual sections instead of a written answer.

The search and answer code (search.py, answer.py, photo.py) is used as it is.
"""
from html import escape

import numpy as np
import streamlit as st

from answer import (
    SUPERVISOR, answer_question, gather_sources, key_configured,
    model_name, organize_steps, provider, safety_sections,
)
from photo import photo_question, read_photo
from search import QUERY_PREFIX, find_codes, load_json, load_searchers
from utils.auth import current_user, request_logout, require_login
from utils.ui import load_css

require_login()   # not signed in and not a guest: go to the Login page
load_css()

NOT_FOUND = "Not found in the manuals. Please ask your supervisor."
ANY_DRIVE = "Any drive (auto)"   # the drive is guessed from the question
MAX_RECENT = 8
EXAMPLES = [
    "ACS355 fault 0004",
    "FC 51 alarm 14",
    "conveyor jammed and the ABB drive tripped",
    "how do I reset a fault on the ACS355",
]


@st.cache_resource(show_spinner="Loading the manuals and search index...")
def get_searchers():
    """Load once and reuse for every question (loading takes a few seconds)."""
    return load_searchers()


def short_name(manual):
    return manual.split(" User")[0].split(" Operating")[0]  # "ABB ACS355", "Danfoss VLT..."


def page_label(manual, page):
    return f"{short_name(manual)}, p.{page}"


def ask(text):
    """Example and recent-search buttons: fill in the question and ask it."""
    st.session_state.question = text
    st.session_state.ask_now = True


def read_uploaded_photo():
    """"Read photo" button: put what the photo shows into the question box.

    It does NOT ask the question: the technician must check the code first,
    because a misread code would give the steps for the wrong fault.
    """
    key = "photo_camera" if st.session_state.get("use_camera") else "photo_upload"
    photo = st.session_state.get(key)
    # A question filled in from an earlier photo must not stay behind:
    # it could give the steps for the wrong fault.
    if st.session_state.get("photo_reading"):
        st.session_state.question = ""
    st.session_state.photo_reading = None
    st.session_state.photo_error = None
    if photo is None:
        st.session_state.photo_error = "Choose or take a photo first."
        return
    try:
        reading = read_photo(photo.getvalue())
    except Exception as error:  # no internet, free-tier limit, not an image...
        st.session_state.photo_error = f"Could not read the photo ({type(error).__name__}: {error})."
        return
    if reading is None:
        st.session_state.photo_error = (
            "No drive display or label could be read in this photo. "
            "Try a sharper, closer photo, or type the code instead."
        )
        return
    st.session_state.photo_reading = reading
    st.session_state.question = photo_question(reading)


def remember(question, outcome):
    """Keep the last few questions of this visit for the sidebar (newest first)."""
    recent = [r for r in st.session_state.setdefault("recent", []) if r["question"] != question]
    st.session_state.recent = ([{"question": question, "outcome": outcome}] + recent)[:MAX_RECENT]


def match_scores(question, sources):
    """How well each source section matches the question, for the Source card.

    Exact fault-code match -> "Exact code". Otherwise the meaning similarity
    (0-100%) between the question and the section, from the same embedding
    index the search uses. Safety sections are added to every answer, so
    they are marked as such instead of getting a score.
    """
    searchers = get_searchers()
    embedding = searchers["embedding"]
    codes = find_codes(question)
    by_key = {(s["manual"], s["page_start"], s["title"]): s for s in searchers["improved"].sections}
    safety_ids = {s["id"] for name in {src["manual"] for src in sources}
                  for s in safety_sections(name, searchers["improved"].sections, manuals)}

    found = [by_key.get((src["manual"], src["page"], src["title"])) for src in sources]
    ids = [str(s["id"]) for s in found if s]
    vectors = {}
    if ids:
        stored = embedding.collection.get(ids=ids, include=["embeddings"])
        query = embedding.model.encode([QUERY_PREFIX + question],
                                       normalize_embeddings=True)[0]
        vectors = {i: float(np.dot(query, v)) for i, v in zip(stored["ids"], stored["embeddings"])}

    labels = []
    for section in found:
        if section is None:
            labels.append("–")
        elif section.get("fault_code") and int(section["fault_code"]) in codes:
            labels.append("Exact code")
        elif section["id"] in safety_ids:
            labels.append("Safety section")
        else:
            labels.append(f"{vectors.get(str(section['id']), 0):.0%} match")
    return labels


# ---------------------------------------------------------------------------
# Sidebar: who is signed in, recent searches, settings
# ---------------------------------------------------------------------------
manuals = load_json("manuals.json")
searchers = get_searchers()
loaded = sorted({s["manual"] for s in searchers["improved"].sections})

with st.sidebar:
    st.markdown(f'<div class="user-chip"><span class="avatar">{escape(current_user()[0].upper())}</span>'
                f'<b>{escape(current_user())}</b></div>', unsafe_allow_html=True)
    if st.button("Log out", key="logout", use_container_width=True):
        request_logout()

    st.markdown('<p class="side-title">Recent searches</p>', unsafe_allow_html=True)
    recent_box = st.container()   # filled at the end, so it includes this question

    st.markdown('<p class="side-title">Answer writer</p>', unsafe_allow_html=True)
    if key_configured():
        st.caption(f"{provider().title()}: `{model_name()}`")
    else:
        st.warning("No API key found in .env, so the app runs in search-only mode.")

# ---------------------------------------------------------------------------
# Top card: question, drive filter, optional photo
# ---------------------------------------------------------------------------
st.markdown('<span class="pill"><span class="dot"></span>Dashboard</span>', unsafe_allow_html=True)
st.markdown('<h1 class="page-title">Diagnose a fault</h1>', unsafe_allow_html=True)
st.markdown('<p class="hero-sub">Always follow your site\'s lockout/tagout procedure. This tool quotes '
            "the manuals word for word. It does not replace a qualified electrician.</p>",
            unsafe_allow_html=True)

with st.container(border=True, key="search-card"):
    with st.form("ask", border=False):
        left, right = st.columns([2.2, 1], vertical_alignment="bottom")
        question = left.text_input(
            "Fault code or problem",
            key="question",
            placeholder="e.g. ACS355 fault 0004, or: drive trips when the motor starts",
        )
        choice = right.selectbox("Drive manual", [ANY_DRIVE] + loaded, format_func=short_name,
                                 help="Pick your drive to search only its manual.")
        asked = st.form_submit_button("Get repair steps", type="primary")
    asked = asked or st.session_state.pop("ask_now", False)
    manual = None if choice == ANY_DRIVE else choice

    with st.expander("📷 Add a photo of the drive's display or label (optional)"):
        st.file_uploader("Upload a photo", type=["jpg", "jpeg", "png", "webp"], key="photo_upload")
        if st.toggle("Use the camera instead", key="use_camera"):
            st.camera_input("Take a photo", key="photo_camera")
        st.button("Read photo", on_click=read_uploaded_photo, disabled=not key_configured(),
                  help=None if key_configured() else "Reading photos needs an API key in .env.")

        if st.session_state.get("photo_error"):
            st.warning(st.session_state.photo_error)
        reading = st.session_state.get("photo_reading")
        if reading:
            found = []
            if reading["display_text"]:
                found.append(f"**Display:** `{' '.join(reading['display_text'].split())}`")
            if reading["drive_model"]:
                found.append(f"**Drive:** {reading['drive_model']}")
            if reading["parts"]:
                found.append(f"**Parts:** {', '.join(reading['parts'])}")
            st.success("Read from the photo:  \n" + "  \n".join(found))
            if reading["fault_code"]:
                st.caption("Check that the code in the question box matches the display, "
                           "then press **Get repair steps**.")
            else:
                st.caption("No fault code was found. Add what is wrong to the question box, "
                           "then press **Get repair steps**.")

    st.caption("Try an example:")
    columns = st.columns(len(EXAMPLES))
    for column, example in zip(columns, EXAMPLES):
        column.button(example, on_click=ask, args=(example,), use_container_width=True)


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
def card_header(icon, title, note=""):
    note = f'<span class="card-note">{escape(note)}</span>' if note else ""
    return f'<div class="card-head"><span class="card-icon">{icon}</span><h3>{escape(title)}</h3>{note}</div>'


def show_not_found(reason):
    with st.container(border=True, key="notfound-card"):
        st.markdown(card_header("?", NOT_FOUND) + f'<p class="muted">{escape(reason)} {escape(SUPERVISOR)}</p>',
                    unsafe_allow_html=True)


def show_answer(question, result):
    if result["status"] == "error":
        st.error(f"**Something went wrong.** {result['reason']}\n\n{result['message']}")
        return
    if result["status"] == "no_match":
        show_not_found(result["reason"])
        return

    if result["fault"]:
        st.markdown(f'<h2 class="fault-title">{escape(result["fault"])}</h2>', unsafe_allow_html=True)

    # 1. Safety checks first
    with st.container(border=True, key="safety-card"):
        items = "".join(
            f'<li>{escape(item["text"])}<span class="cite">'
            f'{escape(page_label(item["source"]["manual"], item["source"]["page_start"]))}</span></li>'
            for item in result["safety_checks"]
        ) or f"<li>No safety text found in the matching sections. {escape(SUPERVISOR)}</li>"
        st.markdown(card_header("!", "Safety checks", "Do these first") + f'<ol class="safety-list">{items}</ol>',
                    unsafe_allow_html=True)

    steps_col, source_col = st.columns([1.7, 1], gap="medium")

    # 2. Repair steps, numbered
    with steps_col, st.container(border=True, key="steps-card"):
        notes, numbered, has_actions = organize_steps(result["steps"])
        body = ""
        if not result["steps"]:
            body = '<p class="muted">The safety checks above answer this question.</p>'
        for step in notes:
            body += (f'<p class="muted">About this fault: {escape(step["cause"])} '
                     f'({escape(page_label(step["source"]["manual"], step["source"]["page_start"]))})</p>')
        rows = ""
        for n, step in enumerate(numbered, start=1):
            text = ""
            if step["cause"]:
                text += f'<div><b>Possible cause:</b> {escape(step["cause"])}</div>'
            if step["action"]:
                # "Do:" only next to a cause; a procedure step is shown as it is.
                action = escape(step["action"])
                text += f"<div><b>Do:</b> {action}</div>" if step["cause"] else f"<div>{action}</div>"
            cite = escape(page_label(step["source"]["manual"], step["source"]["page_start"]))
            rows += f'<li><span class="num">{n}</span><div>{text}<span class="cite">{cite}</span></div></li>'
        if rows:
            body += f'<ol class="step-list">{rows}</ol>'
        if result["steps"] and not has_actions:
            body += f'<p class="warn-line">The manual lists the cause but no repair steps. {escape(SUPERVISOR)}</p>'
        st.markdown(card_header("✓", "Repair steps") + body, unsafe_allow_html=True)

    # 3. Source: manual, page, match score
    with source_col, st.container(border=True, key="source-card"):
        scores = match_scores(question, result["sources"])
        rows = "".join(
            f'<li><div><b>{escape(short_name(s["manual"]))}</b> · page {s["page"]}'
            f'<div class="muted small">{escape(s["title"])}</div></div>'
            f'<span class="score">{escape(score)}</span></li>'
            for s, score in zip(result["sources"], scores)
        )
        st.markdown(card_header("§", "Source") + f'<ul class="source-list">{rows}</ul>', unsafe_allow_html=True)
        if result["dropped"]:
            st.caption(f"{result['dropped']} line(s) were removed because they were not "
                       "found word for word in the manual.")

    with st.expander("Read the manual text these lines were copied from"):
        for source in result["sources"]:
            st.markdown(f"**{page_label(source['manual'], source['page'])}: {source['title']}**")
            st.text(source["text"])


def show_search_only(question):
    """No API key: show the matching sections instead of a written answer."""
    sources, reason = gather_sources(
        question, searchers, searchers["improved"].sections, manuals, manual
    )
    if reason:
        show_not_found(reason)
        return "no_match"
    st.info("Search-only mode: add an API key to .env to get a written answer. "
            "The safety sections are shown first: read them before the others.")
    safety_ids = {
        s["id"]
        for name in {s["manual"] for s in sources}
        for s in safety_sections(name, searchers["improved"].sections, manuals)
    }
    for key, title, group in (
        ("safety-card", "Safety sections: read these first", [s for s in sources if s["id"] in safety_ids]),
        ("source-card", "Matching manual sections", [s for s in sources if s["id"] not in safety_ids]),
    ):
        if not group:
            continue
        with st.container(border=True, key=key):
            st.markdown(card_header("!" if key == "safety-card" else "§", title), unsafe_allow_html=True)
            for section in group:
                with st.expander(f"{page_label(section['manual'], section['page_start'])}: {section['title']}"):
                    st.text(section["text"])
    return "answer"


if asked and question.strip():
    if key_configured():
        with st.spinner("Searching the manuals and writing the answer..."):
            result = answer_question(question, searchers, manuals=manuals, manual=manual)
        show_answer(question, result)
        outcome = result["status"]
    else:
        outcome = show_search_only(question)
    remember(question, outcome)
elif asked:
    st.warning("Type a fault code or describe the problem first.")


def show_recent():
    """Sidebar list of this visit's questions; click one to ask it again."""
    recent = st.session_state.get("recent", [])
    if not recent:
        st.caption("Your questions from this visit will show here.")
    for n, item in enumerate(recent):
        mark = "●" if item["outcome"] == "answer" else "○"
        st.button(f"{mark}  {item['question']}", key=f"recent_{n}", on_click=ask,
                  args=(item["question"],), use_container_width=True)
    if recent:
        st.caption("● answered   ○ not found")


with recent_box:
    show_recent()
