"""Phase 5: the Maintenance Copilot web app.

Run:  streamlit run app.py
Then open http://localhost:8501 in a browser.

A technician picks the drive, types a fault code or describes the problem,
and gets: safety checks first, then repair steps, then the manual pages.
Without an API key the app still works in "search only" mode: it shows the
matching manual sections instead of a written answer.
"""
import streamlit as st

from answer import (
    SUPERVISOR, answer_question, gather_sources, key_configured,
    model_name, organize_steps, provider, safety_sections,
)
from photo import photo_question, read_photo
from search import load_json, load_searchers

st.set_page_config(page_title="Maintenance Copilot", page_icon="🔧", layout="centered")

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


def page_label(section):
    return f"{short_name(section['manual'])}, p.{section['page_start']}"


def use_example(text):
    """Example button: fill in the question and ask it right away."""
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


# ---------------------------------------------------------------------------
# Sidebar: drive picker and settings
# ---------------------------------------------------------------------------
manuals = load_json("manuals.json")
searchers = get_searchers()
loaded = sorted({s["manual"] for s in searchers["improved"].sections})

with st.sidebar:
    st.header("Settings")
    choice = st.selectbox(
        "Drive",
        ["Any drive (guess from the question)"] + loaded,
        format_func=short_name,
        help="Pick your drive to search only its manual.",
    )
    manual = None if choice.startswith("Any drive") else choice

    st.subheader("Loaded manuals")
    for name in loaded:
        st.caption(f"• {name}")

    st.subheader("Answer writer")
    if key_configured():
        st.caption(f"{provider().title()}: `{model_name()}`")
    else:
        st.warning("No API key found in .env, so the app runs in search-only mode.")

# ---------------------------------------------------------------------------
# Main page
# ---------------------------------------------------------------------------
st.title("🔧 Maintenance Copilot")
st.caption("Repair steps for motor drives (VFDs), quoted from the equipment manuals.")
st.info(
    "Always follow your site's lockout/tagout procedure. This tool quotes the manuals "
    "word for word. It does not replace a qualified electrician.",
    icon="⚠️",
)

with st.expander("📷 Use a photo of the drive's display or label"):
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

with st.form("ask"):
    question = st.text_input(
        "Fault code or problem",
        key="question",
        placeholder="e.g. ACS355 fault 0004, or: drive trips when the motor starts",
    )
    asked = st.form_submit_button("Get repair steps", type="primary")
asked = asked or st.session_state.pop("ask_now", False)

st.caption("Examples:")
columns = st.columns(len(EXAMPLES))
for column, example in zip(columns, EXAMPLES):
    column.button(example, on_click=use_example, args=(example,), use_container_width=True)


def show_answer(result):
    if result["status"] == "error":
        st.error(f"**Something went wrong.** {result['reason']}\n\n{result['message']}")
        return
    if result["status"] == "no_match":
        st.warning(f"**No good match in the manuals.** {result['reason']}\n\n{result['message']}")
        return

    if result["fault"]:
        st.subheader(result["fault"])

    # 1. Safety first
    with st.container(border=True):
        st.markdown("#### ⚠️ Safety checks: do these first")
        if not result["safety_checks"]:
            st.write(f"No safety text found in the matching sections. {SUPERVISOR}")
        for n, item in enumerate(result["safety_checks"], start=1):
            st.markdown(f"{n}. {item['text']}  \n<small>{page_label(item['source'])}</small>",
                        unsafe_allow_html=True)

    # 2. Steps
    st.markdown("#### 🛠️ Steps")
    if not result["steps"]:
        st.info("The safety checks above answer this question.")
    notes, numbered, has_actions = organize_steps(result["steps"])
    for step in notes:
        st.caption(f"About this fault: {step['cause']} ({page_label(step['source'])})")
    for n, step in enumerate(numbered, start=1):
        lines = []
        if step["cause"]:
            lines.append(f"**Possible cause:** {step['cause']}")
        if step["action"]:
            # "Do:" only next to a cause; a procedure step is shown as it is.
            lines.append(f"**Do:** {step['action']}" if step["cause"] else step["action"])
        lines.append(f"<small>{page_label(step['source'])}</small>")
        st.markdown(f"{n}. " + "  \n".join(lines), unsafe_allow_html=True)
    if result["steps"] and not has_actions:
        st.warning(f"The manual lists the cause but no repair steps. {SUPERVISOR}")

    # 3. Sources
    st.markdown("#### 📄 Sources")
    st.caption("Open a source to read the manual text the answer was copied from.")
    for source in result["sources"]:
        with st.expander(f"{short_name(source['manual'])}, PDF page {source['page']}: {source['title']}"):
            st.text(source["text"])
    if result["dropped"]:
        st.caption(f"{result['dropped']} line(s) were removed because they were not "
                   "found word for word in the manual.")


def show_search_only(question):
    """No API key: show the matching sections instead of a written answer."""
    sources, reason = gather_sources(
        question, searchers, searchers["improved"].sections, manuals, manual
    )
    if reason:
        st.warning(f"**No good match in the manuals.** {reason}\n\n{SUPERVISOR}")
        return
    st.info("Search-only mode: add an API key to .env to get a written answer. "
            "The safety sections are shown first: read them before the others.")
    safety_ids = {
        s["id"]
        for name in {s["manual"] for s in sources}
        for s in safety_sections(name, searchers["improved"].sections, manuals)
    }
    sources = sorted(sources, key=lambda s: s["id"] not in safety_ids)  # safety first
    for section in sources:
        with st.expander(f"{page_label(section)}: {section['title']}", expanded=True):
            st.text(section["text"])


if asked and question.strip():
    if key_configured():
        with st.spinner("Searching the manuals and writing the answer..."):
            result = answer_question(question, searchers, manuals=manuals, manual=manual)
        show_answer(result)
    else:
        show_search_only(question)
elif asked:
    st.warning("Type a fault code or describe the problem first.")
