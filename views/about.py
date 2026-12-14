"""About page: the project explained in cards that fade in as you scroll.

Cards: The problem, How it works, Manuals covered, Results, Limitations,
Future work, About me. Every number comes from the project's files
(utils/data.py), never typed in by hand.

How the scroll animation works: each card starts hidden and a little lower.
A small script (IntersectionObserver) watches the cards and, when a card
comes onto the screen, adds the class "visible", which slides it up and
fades it in (the CSS is in assets/style.css). If the script does not run,
the cards are simply shown without animation.
"""
from html import escape

import streamlit as st

from utils.data import answer_summary, load_profile, manuals_overview, project_stats, retrieval_rows
from utils.ui import load_css

load_css()
stats = project_stats()


def card(title, body, label=""):
    """One About card. `body` is HTML."""
    tag = f'<span class="pill">{escape(label)}</span>' if label else ""
    return f'<section class="about-card reveal">{tag}<h2>{escape(title)}</h2>{body}</section>'


def number(value):
    return "–" if value is None else escape(str(value))


# ---------------------------------------------------------------------------
# The cards
# ---------------------------------------------------------------------------
problem = card("The problem", """
<p>When a motor drive (VFD) stops a production line, the technician sees a fault code
and has to find the fix in a manual that can be hundreds of pages long. That takes time,
and a general chatbot is not safe here: it can invent repair steps or skip the safety
warnings.</p>
<p>This project finds the right manual section in seconds and only ever shows text that
is really in the manual, with the page it came from.</p>""", "01")

STEPS = [
    ("Extract", f"PyMuPDF reads the PDF manuals. Fault tables are read row by row. "
                f"Result: {number(stats['sections'])} sections, each with its manual and page."),
    ("Index", "Every section goes into a keyword index (BM25) and a meaning index "
              "(embeddings in Chroma)."),
    ("Retrieve", "Exact fault-code lookup, then keyword and meaning results are merged "
                 "(hybrid search). The best 5 sections are kept."),
    ("Answer", "The LLM picks quotes from those sections. Code checks every line word for "
               "word against the manual. Safety checks first, then steps, then pages."),
]
flow = "".join(
    f'<div class="flow-step"><div class="flow-num">{i}</div><h3>{name}</h3><p>{escape(text)}</p></div>'
    + ('<div class="flow-arrow">→</div>' if i < len(STEPS) else "")
    for i, (name, text) in enumerate(STEPS, start=1)
)
how = card("How it works", f'<div class="flow">{flow}</div>', "02")

manual_rows = "".join(
    f"<tr><td>{escape(m['name'])}</td>"
    + (f"<td>{m['sections']}</td><td>{m['fault_codes']}</td><td><span class='status ok'>Loaded</span></td>"
       if m["loaded"] else
       "<td>–</td><td>–</td><td><span class='status'>Not loaded yet</span></td>")
    + "</tr>"
    for m in manuals_overview()
)
manuals = card("Manuals covered", f"""
<p>Public manuals from the makers' websites. The PDFs are not in the GitHub repository.</p>
<div class="table-wrap"><table><thead><tr><th>Manual</th><th>Sections</th><th>Fault codes</th><th></th></tr></thead>
<tbody>{manual_rows}</tbody></table></div>""", "03")

NAMES = {"keyword": "Keyword (BM25)", "embedding": "Semantic (embeddings)",
         "hybrid": "Hybrid (keyword + semantic)", "improved": "Hybrid + fault-code lookup (used)"}
result_rows = "".join(
    f"<tr class='{'best' if r['method'] == 'improved' else ''}'><td>{escape(NAMES.get(r['method'], r['method']))}</td>"
    f"<td>{escape(r['top1'])}</td><td>{escape(r['top3'])}</td></tr>"
    for r in retrieval_rows()
)
answers = answer_summary() or {}
results = card("Results", f"""
<p>50 test questions (fault codes, symptoms and procedures). A result is right if it is the
expected manual page.</p>
<div class="table-wrap"><table><thead><tr><th>Search method</th><th>Top-1</th><th>Top-3</th></tr></thead>
<tbody>{result_rows}</tbody></table></div>
<p class="note">Full answers from the right section: <b>{number(answers.get('right'))}</b>.
Questions the manuals cannot answer that correctly got "no good match":
<b>{number(answers.get('refused'))}</b>. These scores are optimistic: the improvements were
tuned on the same questions.</p>""", "04")

LIMITS = [
    "Only two manuals are loaded so far.",
    "The Danfoss guide lists causes but no repair actions for its alarms.",
    "The test questions are not yet verified by hand, and the tuning used the same questions.",
    "Page numbers are PDF page numbers, not the numbers printed on the pages.",
    "Photo input was tested only on drawn pictures, not real drive displays.",
    "On the free Gemini tier, Google may use what is sent to improve its products.",
]
limitations = card("Limitations", "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in LIMITS) + "</ul>", "05")

FUTURE = [
    "Add more drive manuals: Siemens, Yaskawa, Schneider, Allen-Bradley PowerFlex.",
    "Verify the test questions by hand and add new questions that were never used for tuning.",
    "Test photo input on real drive displays and with the camera.",
    "Compare a bigger LLM with the free model on the same questions.",
]
future = card("Future work", "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in FUTURE) + "</ul>", "06")

profile = load_profile()
links = "".join(
    f'<a class="link-button" href="{escape(url)}" target="_blank" rel="noopener">{label}</a>'
    for label, url in (("GitHub", profile.get("github")), ("LinkedIn", profile.get("linkedin")))
    if url
)
me = card("About me", f"""
<p><b>{escape(profile.get('name', ''))}</b><br>{escape(profile.get('role', ''))}</p>
<div class="links">{links}</div>""", "07")

SCRIPT = """
<script>
  // Fade the cards in when they come onto the screen.
  const cards = document.querySelectorAll(".reveal");
  document.querySelector(".about").classList.add("animate");   // hide them first
  const watcher = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add("visible");
        watcher.unobserve(entry.target);   // animate each card only once
      }
    }
  }, { threshold: 0.12 });
  cards.forEach((c) => watcher.observe(c));
  // Safety net: if the watcher has not shown anything after 2 seconds
  // (old browser, page in the background), show every card.
  setTimeout(() => {
    if (!document.querySelector(".reveal.visible")) {
      cards.forEach((c) => c.classList.add("visible"));
    }
  }, 2000);
</script>
"""

# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------
st.markdown('<span class="pill"><span class="dot"></span>About the project</span>', unsafe_allow_html=True)
st.markdown('<h1 class="hero-title">How Maintenance Copilot works</h1>', unsafe_allow_html=True)
st.markdown('<p class="hero-sub">From PDF manuals to a cited repair procedure, '
            "and how well it really works.</p>", unsafe_allow_html=True)

st.html(
    '<div class="about">' + problem + how + manuals + results + limitations + future + me + "</div>"
    + SCRIPT,
    unsafe_allow_javascript=True,
)
