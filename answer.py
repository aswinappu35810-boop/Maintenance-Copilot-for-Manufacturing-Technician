"""Phase 4: turn search results into an answer a technician can follow.

Order of the answer: safety checks, then steps, then source pages.

Safety rules, enforced in code, not only in the prompt:
  * Claude may only COPY sentences from the manual sections we give it.
    Every safety check, cause and action is checked word for word
    against the manual text. Anything not found is thrown away.
  * Source pages come from our own section data, never from Claude.
  * If there is no good match, the answer says so and tells the
    technician to ask a supervisor. Four checks can decide this:
      1. the question has a fault code that no manual contains
      2. the best search result is not similar enough to the question
      3. Claude says the sections do not describe the problem
      4. nothing Claude quoted could be found in the manual text

The LLM is chosen in .env: LLM_PROVIDER=gemini (free tier, the default)
or LLM_PROVIDER=claude (paid). Both get the same prompt and the same
answer format, and both answers go through the same word-for-word check.
"Claude" in the comments below means whichever LLM is chosen.

Run:  python answer.py "ACS355 fault 0004"
      python answer.py --dry-run "ACS355 fault 0004"   (no API call: shows
                                                       what the LLM would get)
Needs an API key in .env (see .env.example) unless you use --dry-run.
"""
import json
import os
import re
import sys

from dotenv import load_dotenv

from search import ROOT, find_codes, load_json, load_searchers

load_dotenv(ROOT / ".env")  # reads the keys and settings from .env

CLAUDE_MODEL = "claude-opus-5-5"
GEMINI_MODEL = "gemini-3.5-flash-lite"  # free tier; change with GEMINI_MODEL in .env
NO_ANSWER = {"match": False, "fault": "", "safety_checks": [], "steps": []}
TOP_K = 5                 # how many search results Claude reads
MIN_SIMILARITY = 0.65     # below this, the best match is too far from the question
SUPERVISOR = "Ask your supervisor before doing any work on the drive."

SYSTEM_PROMPT = """You help maintenance technicians repair variable frequency drives (VFDs).
You get a technician's question and numbered sections [S1], [S2]... from equipment manuals.

Rules:
- Use only the sections. Never add advice, values or warnings of your own.
- Every quote must be copied word for word from one section: a sentence, or part of a
  sentence. Do not reword, shorten words, or join text from different places.
- safety_checks: warnings and precautions from the sections that the technician must
  follow before or during the work, such as disconnecting power, waiting for capacitors
  to discharge, or measuring that no voltage is present. Most important first.
- steps: what answers the technician's question, in the order to follow.
  For a fault or a problem: the possible causes and their actions, in the order the
  technician should check them. "cause" is the cause quote and "action" is the
  matching action quote. Use "" for an action the section does not give.
  For a procedure or a question about the drive (how to reset it, how long to wait,
  how often to do maintenance): put each step or fact that answers the question in
  "action" and use "" for "cause". A quote may be in both safety_checks and steps.
- source: the number of the section the quote comes from (2 for [S2]).
- fault: the fault as the manual names it, for example "Fault 0004 SHORT CIRC",
  or "" if the question is not about a fault.
- If the sections do not answer the technician's question, set match to false,
  fault to "", and leave both lists empty."""

# The JSON shape Claude must answer in (structured output).
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "match": {"type": "boolean"},
        "fault": {"type": "string"},
        "safety_checks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"quote": {"type": "string"}, "source": {"type": "integer"}},
                "required": ["quote", "source"],
                "additionalProperties": False,
            },
        },
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "cause": {"type": "string"},
                    "action": {"type": "string"},
                    "source": {"type": "integer"},
                },
                "required": ["cause", "action", "source"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["match", "fault", "safety_checks", "steps"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------------------
# 1. Pick the sections Claude will read
# ---------------------------------------------------------------------------

def safety_sections(manual_name, sections, manuals):
    """The general safety sections of a manual, listed in manuals.json."""
    manual = next((m for m in manuals if m["name"] == manual_name), {})
    found = []
    for wanted in manual.get("safety_sections", []):
        found += [
            s for s in sections
            if s["manual"] == manual_name
            and s["title"] == wanted["title"]
            and s["page_start"] in wanted["pages"]
        ]
    return found


def gather_sources(question, searchers, sections, manuals, manual=None):
    """Return (sources, reason). reason is set when there is no good match.

    manual: search only this manual (None = guess from the question).
    """
    results = searchers["improved"].search(question, k=TOP_K, manual=manual)
    exact = [s for s, score in results if score == 1.0]  # exact code matches

    # Check 1: a fault code that no manual has.
    if find_codes(question) and not exact:
        return [], "That fault code is not in the loaded manuals."

    # Check 2: the closest section is not close enough in meaning.
    if not exact:
        best = searchers["embedding"].search(question, k=1)
        if not best or best[0][1] < MIN_SIMILARITY:
            return [], "No manual section is close enough to this question."

    found = [s for s, _ in results]
    # Always add the safety sections of each manual the results come from.
    for manual_name in dict.fromkeys(s["manual"] for s in found):
        found += safety_sections(manual_name, sections, manuals)
    unique = list({s["id"]: s for s in found}.values())
    return unique, None


def format_sources(sources):
    """Number the sections for Claude: [S1], [S2]..."""
    blocks = []
    for number, s in enumerate(sources, start=1):
        blocks.append(f"[S{number}] {s['manual']}, page {s['page_start']}\n{s['text']}")
    return "\n\n".join(blocks)


# ---------------------------------------------------------------------------
# 2. Ask the LLM
# ---------------------------------------------------------------------------

def provider():
    return os.environ.get("LLM_PROVIDER", "gemini").strip().lower()


def model_name():
    if provider() == "claude":
        return CLAUDE_MODEL
    return os.environ.get("GEMINI_MODEL", GEMINI_MODEL)


def user_message(question, sources_text):
    return f"Technician's question: {question}\n\nManual sections:\n\n{sources_text}"


def ask_llm(question, sources_text):
    """Send the question and sections to the chosen LLM. Returns a dict."""
    if provider() == "claude":
        return ask_claude(question, sources_text)
    return ask_gemini(question, sources_text)


def ask_gemini(question, sources_text):
    """Google Gemini (free tier). The key comes from GEMINI_API_KEY in .env."""
    from google import genai

    client = genai.Client()
    response = client.models.generate_content(
        model=model_name(),
        contents=user_message(question, sources_text),
        config={
            "system_instruction": SYSTEM_PROMPT,
            "response_mime_type": "application/json",
            "response_json_schema": ANSWER_SCHEMA,
        },
    )
    if not response.text:  # empty when Gemini blocks a reply
        return NO_ANSWER
    return json.loads(response.text)


def ask_claude(question, sources_text):
    """Anthropic Claude (paid). The key comes from ANTHROPIC_API_KEY in .env."""
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=16000,
        # If Claude declines for a safety reason, the API retries on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM_PROMPT,
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": ANSWER_SCHEMA},
        },
        messages=[{"role": "user", "content": user_message(question, sources_text)}],
    )
    if response.stop_reason == "refusal":
        return NO_ANSWER
    text = next(block.text for block in response.content if block.type == "text")
    return json.loads(text)


# ---------------------------------------------------------------------------
# 3. Check every quote against the manual text
# ---------------------------------------------------------------------------

def normalize(text):
    """Lowercase and keep only words, numbers and a few signs.

    So line breaks, bullets and table separators do not matter: our table
    rows use "|" between cells, and the LLM often copies a row with ":"
    instead. The words themselves must still match exactly.
    """
    text = text.lower().replace("•", " ")
    return " ".join(re.findall(r"[a-z0-9%°.,;()/+\-<>=']+", text))


def is_in_source(quote, source):
    return bool(quote.strip()) and normalize(quote) in normalize(source["text"])


def same_row(cause, action, source):
    """True if cause and action are on the same line (table row) of the source."""
    return any(
        normalize(cause) in normalize(line) and normalize(action) in normalize(line)
        for line in source["text"].split("\n")
    )


def fix_pairs(steps):
    """In fault tables, a cause and its action must come from the same row.

    If the LLM paired a cause with another row's action, show them apart:
    the cause on its own, and the action only if no other step has it.
    """
    fixed = []
    for step in steps:
        paired = not (step["cause"] and step["action"] and step["source"]["fault_code"])
        if paired or same_row(step["cause"], step["action"], step["source"]):
            fixed.append(step)
        else:
            fixed.append({**step, "action": ""})
            fixed.append({**step, "cause": ""})
    # Drop an action-only step whose action already appears in a real pair.
    paired_actions = {normalize(s["action"]) for s in fixed if s["cause"] and s["action"]}
    return [s for s in fixed if s["cause"] or normalize(s["action"]) not in paired_actions]


def check_answer(raw, sources):
    """Keep only quotes found word for word in their source section."""
    def source_for(item):
        number = item["source"]
        return sources[number - 1] if 1 <= number <= len(sources) else None

    safety, steps, dropped = [], [], 0
    for item in raw.get("safety_checks", []):
        source = source_for(item)
        if source and is_in_source(item["quote"], source):
            safety.append({"text": item["quote"], "source": source})
        else:
            dropped += 1
    for item in raw.get("steps", []):
        source = source_for(item)
        cause = item["cause"] if source and is_in_source(item["cause"], source) else ""
        action = item["action"] if source and is_in_source(item["action"], source) else ""
        dropped += (bool(item["cause"]) and not cause) + (bool(item["action"]) and not action)
        if cause or action:
            steps.append({"cause": cause, "action": action, "source": source})
    return safety, fix_pairs(steps), dropped


# ---------------------------------------------------------------------------
# 4. Put it together
# ---------------------------------------------------------------------------

def no_match(reason):
    return {"status": "no_match", "reason": reason, "message": SUPERVISOR}


def answer_question(question, searchers=None, ask=ask_llm, manuals=None, manual=None):
    """Answer one question. Returns a dict the app can show.

    status is "answer", "no_match" or "error". Tests pass a fake `ask` and fake
    searchers and manuals, so they need no API key and no real manuals.
    manual: search only this manual (None = guess from the question).
    """
    searchers = searchers or load_searchers()
    sections = searchers["improved"].sections
    manuals = manuals or load_json("manuals.json")

    sources, reason = gather_sources(question, searchers, sections, manuals, manual)
    if reason:
        return no_match(reason)

    try:
        raw = ask(question, format_sources(sources))
    except Exception as error:  # no internet, bad key, free-tier limit reached...
        return {
            "status": "error",
            "reason": f"The answer service failed ({type(error).__name__}: {error}).",
            "message": "Try again in a minute. " + SUPERVISOR,
        }
    # Check 3: Claude says the sections don't cover the problem.
    if not raw.get("match"):
        return no_match("The manual sections found do not describe this problem.")

    safety, steps, dropped = check_answer(raw, sources)

    # For a question about safety ("how long must I wait after switching off?")
    # the LLM repeats safety checks as steps. Show each line once: in the
    # safety checks. If every step was such a repeat, the safety checks alone
    # are the answer.
    safety_texts = [normalize(item["text"]) for item in safety]

    def repeats_safety(step):
        return not step["cause"] and any(normalize(step["action"]) in t for t in safety_texts)

    safety_only = bool(steps) and all(repeats_safety(s) for s in steps)
    steps = [s for s in steps if not repeats_safety(s)]

    # Check 4: nothing usable survived the word-for-word check.
    if not steps and not safety_only:
        return no_match("No repair steps could be confirmed in the manual text.")

    # Every section a kept quote came from, in page order.
    used = {item["source"]["id"]: item["source"] for item in safety + steps}
    ordered = sorted(used.values(), key=lambda s: (s["manual"], s["page_start"]))
    # Name the fault with the manual's own title when the steps come from a
    # fault table (the LLM names it slightly differently each time).
    fault_titles = [s["source"]["title"] for s in steps if s["source"].get("fault_code")]
    return {
        "status": "answer",
        "fault": fault_titles[0] if fault_titles else raw.get("fault", ""),
        "safety_checks": safety,
        "steps": steps,
        "sources": [
            {"manual": s["manual"], "page": s["page_start"], "title": s["title"], "text": s["text"]}
            for s in ordered
        ],
        "dropped": dropped,  # how many quotes failed the check
    }


def key_configured():
    """True if .env has a real key for the chosen LLM."""
    name = "ANTHROPIC_API_KEY" if provider() == "claude" else "GEMINI_API_KEY"
    key = os.environ.get(name, "")
    return bool(key) and key != "your-key-here"


def organize_steps(steps):
    """Split steps for display. Returns (notes, numbered, has_actions).

    A line with a cause but no action, next to real steps, is only a
    description of the fault (like "Output current has exceeded trip
    level"), so it becomes a note instead of a numbered step.
    """
    has_actions = any(step["action"] for step in steps)
    notes = [s for s in steps if has_actions and not s["action"]]
    numbered = [s for s in steps if not (has_actions and not s["action"])]
    return notes, numbered, has_actions


def print_answer(result):
    if result["status"] != "answer":
        print("NO GOOD MATCH IN THE MANUALS" if result["status"] == "no_match" else "ERROR")
        print(result["reason"])
        print(result["message"])
        return

    def page(source):
        return f"({source['manual'].split()[0]} p.{source['page_start']})"

    if result["fault"]:
        print(f"FAULT: {result['fault']}\n")
    print("SAFETY CHECKS (do these first)")
    if not result["safety_checks"]:
        print(f"  None found in the manual sections. {SUPERVISOR}")
    for n, item in enumerate(result["safety_checks"], start=1):
        print(f"  {n}. {item['text']} {page(item['source'])}")

    print("\nSTEPS")
    if not result["steps"]:
        print("  The safety checks above answer this question.")
    notes, numbered, has_actions = organize_steps(result["steps"])
    for step in notes:
        print(f"  About this fault: {step['cause']} {page(step['source'])}")
    for n, step in enumerate(numbered, start=1):
        if step["cause"] and not has_actions:
            print(f"  {n}. Possible cause: {step['cause']} {page(step['source'])}")
        elif step["cause"]:
            print(f"  {n}. Possible cause: {step['cause']}")
            print(f"     Do: {step['action']} {page(step['source'])}")
        else:
            print(f"  {n}. {step['action']} {page(step['source'])}")
    if result["steps"] and not has_actions:
        print(f"\n  The manual lists the cause but no repair steps. {SUPERVISOR}")
    print("\nSOURCES")
    for line in dict.fromkeys(f"{s['manual']}, PDF page {s['page']}: {s['title']}" for s in result["sources"]):
        print(f"  - {line}")
    if result["dropped"]:
        print(f"\n({result['dropped']} line(s) removed: not found word for word in the manual.)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    question = " ".join(a for a in args if a != "--dry-run") or "ACS355 fault 0004"

    if dry_run:
        searchers = load_searchers()
        sources, reason = gather_sources(
            question, searchers, searchers["improved"].sections, load_json("manuals.json")
        )
        print(reason or format_sources(sources))
        return
    print_answer(answer_question(question))


if __name__ == "__main__":
    main()
