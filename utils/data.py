"""Read the numbers the website shows from the project's own files,
so the pages never show a number typed in by hand.

  data/sections.jsonl   the manual sections (made by ingest.py)
  manuals.json          the list of manuals
  results/retrieval.md  search scores (made by evaluate.py)
  results/answers.md    full answer scores (made by evaluate_answers.py)
  profile.json          your name and links for the About page

Every function returns None (or an empty list) for a file that is missing,
and the pages then show "–" instead of crashing.
"""
import json
import re
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent


def _read(name):
    path = ROOT / name
    return path.read_text(encoding="utf-8") if path.exists() else None


@st.cache_data
def load_sections():
    text = _read("data/sections.jsonl")
    return [json.loads(line) for line in text.splitlines() if line.strip()] if text else []


@st.cache_data
def project_stats():
    """Numbers for the Home page: manuals, sections, fault codes, top-3 accuracy."""
    sections = load_sections()
    improved = next((r for r in retrieval_rows() if r["method"] == "improved"), None)
    return {
        "manuals": len({s["manual"] for s in sections}) if sections else None,
        "sections": len(sections) if sections else None,
        "fault_codes": sum(1 for s in sections if s.get("fault_code")) if sections else None,
        "top3": improved["top3"] if improved else None,
    }


@st.cache_data
def retrieval_rows():
    """The search score table from results/retrieval.md, one dict per method."""
    text = _read("results/retrieval.md")
    if not text:
        return []
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        # Data rows look like: keyword | 48% | 70% | 90% | 33% | 92%
        if len(cells) == 6 and cells[1].endswith("%"):
            method, top1, top3, code, symptom, procedure = cells
            rows.append({"method": method, "top1": top1, "top3": top3,
                         "code": code, "symptom": symptom, "procedure": procedure})
    return rows


@st.cache_data
def answer_summary():
    """Headline numbers from results/answers.md (None if missing)."""
    text = _read("results/answers.md")
    if not text:
        return None
    # | all | 50 | 100% | 96% | 4% | ...  ->  questions, answered, right section
    row = re.search(r"^\| all \| (\d+) \| (\d+%) \| (\d+%) \|", text, re.M)
    refused = re.search(r'no good match": (\d+) of (\d+)', text)
    return {
        "questions": row.group(1) if row else None,
        "right": row.group(3) if row else None,
        "refused": f"{refused.group(1)} of {refused.group(2)}" if refused else None,
    }


@st.cache_data
def manuals_overview():
    """Each manual in manuals.json, with how many sections and fault codes were loaded."""
    manuals = json.loads(_read("manuals.json") or "[]")
    sections = load_sections()
    overview = []
    for manual in manuals:
        own = [s for s in sections if s["manual"] == manual["name"]]
        overview.append({
            "name": manual["name"],
            "loaded": bool(own),
            "sections": len(own),
            "fault_codes": sum(1 for s in own if s.get("fault_code")),
        })
    return overview


@st.cache_data
def load_profile():
    """Your name and links (profile.json). Empty links are not shown."""
    return json.loads(_read("profile.json") or "{}")
