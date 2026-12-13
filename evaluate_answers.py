"""Phase 7: check the full answers (search + LLM + word-for-word check).

For the 50 test questions (eval_questions.json) it measures:
  answered        the app gave an answer (not "no match" and not an error)
  right section   at least one step comes from a right section
                  (same rule as evaluate.py: manual, page and fault code)
  wrong section   it answered, but no step comes from a right section
  safety checks   the answer starts with at least one safety check
  removed lines   quotes the LLM made up or changed: the word-for-word
                  check found them and removed them before showing the answer
For questions the manuals cannot answer (eval_negative.json) it measures
how often the app correctly says "no good match".

This calls the LLM up to about 60 times. On the Gemini free tier it waits
between calls to stay under the per-minute limit, so it takes several minutes.

Run:  python evaluate_answers.py        (all questions)
      python evaluate_answers.py 3      (only the first 3 of each set: a quick check)
Saves results/answers.md (scores, no manual text, safe for GitHub) and
data/answer_log.jsonl (the full answers with quotes; data/ stays out of GitHub).
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

from answer import answer_question, model_name, provider
from check_questions import is_answer
from search import load_json, load_searchers

ROOT = Path(__file__).parent
WAIT = 6          # seconds between questions (free tier: about 10 calls a minute)
RETRY_WAIT = 65   # after an error (often the per-minute limit), wait this long and retry
TYPES = ["code", "symptom", "procedure"]


def ask(question, searchers, manuals):
    """Answer one question. Retries twice if the LLM service fails."""
    for attempt in range(3):
        start = time.time()
        result = answer_question(question, searchers, manuals=manuals)
        seconds = time.time() - start
        if result["status"] != "error" or attempt == 2:
            return result, seconds
        print(f"    error, waiting {RETRY_WAIT}s: {result['reason'][:120]}")
        time.sleep(RETRY_WAIT)


def count_lines(result):
    """How many quotes the answer shows (safety checks, causes and actions)."""
    steps = result.get("steps", [])
    return len(result.get("safety_checks", [])) + sum(bool(s["cause"]) + bool(s["action"]) for s in steps)


def log_entry(q, result, seconds, right=None):
    """Everything about one answer, for data/answer_log.jsonl."""
    return {
        "id": q["id"],
        "question": q["question"],
        "status": result["status"],
        "reason": result.get("reason", ""),
        "fault": result.get("fault", ""),
        "right_section": right,
        "safety": [
            {"text": s["text"], "manual": s["source"]["manual"], "page": s["source"]["page_start"]}
            for s in result.get("safety_checks", [])
        ],
        "steps": [
            {"cause": s["cause"], "action": s["action"], "manual": s["source"]["manual"],
             "page": s["source"]["page_start"], "title": s["source"]["title"]}
            for s in result.get("steps", [])
        ],
        "dropped": result.get("dropped", 0),
        "seconds": round(seconds, 1),
    }


def percent(hits, total):
    return f"{100 * hits / total:.0f}%" if total else "-"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    questions = load_json("eval_questions.json")[:limit]
    negatives = load_json("eval_negative.json")[:limit]
    searchers = load_searchers()
    manuals = load_json("manuals.json")
    log, rows, neg_rows = [], [], []

    # counts[group] = {"total", "answered", "right", "wrong", "safety", "no_match", "error"}
    counts = {g: dict.fromkeys(["total", "answered", "right", "wrong", "safety", "no_match", "error"], 0)
              for g in TYPES + ["all"]}
    kept_lines = removed_lines = 0
    times = []

    print(f"Answering {len(questions)} test questions with {provider()} ({model_name()})...")
    for q in questions:
        result, seconds = ask(q["question"], searchers, manuals)
        # Judge an answer by its steps; a safety question answered only by
        # safety checks is judged by those.
        used = result.get("steps") or result.get("safety_checks", [])
        sources = [item["source"] for item in used]
        right = any(is_answer(src, a) for src in sources for a in q["answers"])
        answered = result["status"] == "answer"
        for group in (q["type"], "all"):
            c = counts[group]
            c["total"] += 1
            c["answered"] += answered
            c["right"] += answered and right
            c["wrong"] += answered and not right
            c["safety"] += answered and bool(result["safety_checks"])
            c["no_match"] += result["status"] == "no_match"
            c["error"] += result["status"] == "error"
        if answered:
            kept_lines += count_lines(result)
            removed_lines += result["dropped"]
            times.append(seconds)
        shown = result.get("fault") or result.get("reason", "")
        verdict = ("right section" if right else "WRONG section") if answered else result["status"]
        rows.append(f"| Q{q['id']} | {q['type']} | {verdict} | "
                    f"{len(result.get('safety_checks', []))} | {result.get('dropped', 0)} | {shown[:60]} |")
        print(f"  Q{q['id']:<3} {verdict:<14} {seconds:4.1f}s  {q['question'][:60]}")
        log.append(log_entry(q, result, seconds, right))
        time.sleep(WAIT)

    print(f"\nAnswering {len(negatives)} questions the manuals cannot answer...")
    refused = 0
    for q in negatives:
        result, seconds = ask(q["question"], searchers, manuals)
        ok = result["status"] == "no_match"
        refused += ok
        what = result.get("reason") if result["status"] != "answer" else "answered: " + result["fault"]
        neg_rows.append(f"| {q['question']} | {'yes' if ok else 'NO'} | {what[:70]} |")
        print(f"  {'ok ' if ok else 'BAD'} {q['question'][:50]:<50} {what[:60]}")
        log.append(log_entry(q, result, seconds))
        time.sleep(WAIT)

    # ---- Write the report -------------------------------------------------
    verified = sum(q["verified"] for q in questions)
    lines = [
        "# Answer results",
        "",
        f"LLM: {provider()} `{model_name()}`, run on {date.today().isoformat()}.",
        f"{len(questions)} test questions ({verified} verified by hand) and "
        f"{len(negatives)} questions the manuals cannot answer.",
        "",
        "## Questions the manuals can answer",
        "",
        "| Type | Questions | Answered | Right section | Wrong section | Has safety checks | Said no match | Errors |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for group in TYPES + ["all"]:
        c = counts[group]
        n = c["total"]
        lines.append(
            f"| {group} | {n} | {percent(c['answered'], n)} | {percent(c['right'], n)} | "
            f"{percent(c['wrong'], n)} | {percent(c['safety'], c['answered'])} of answered | "
            f"{percent(c['no_match'], n)} | {c['error']} |"
        )
    total_lines = kept_lines + removed_lines
    lines += [
        "",
        f"- Lines removed by the word-for-word check: {removed_lines} of {total_lines} "
        f"({percent(removed_lines, total_lines)}). These were made up or changed by the LLM "
        "and were never shown.",
        f"- Average time per answer: {sum(times) / len(times):.1f} s." if times else "",
        "",
        "## Questions the manuals cannot answer",
        "",
        f"Correctly said \"no good match\": {refused} of {len(negatives)}.",
        "",
        "| Question | No match? | What the app said |",
        "|---|---|---|",
        *neg_rows,
        "",
        "## Every test question",
        "",
        "| Q | Type | Result | Safety checks | Lines removed | Fault shown / reason |",
        "|---|---|---|---|---|---|",
        *rows,
    ]
    report = "\n".join(lines) + "\n"
    print("\n" + report)

    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "answers.md").write_text(report, encoding="utf-8")
    with open(ROOT / "data" / "answer_log.jsonl", "w", encoding="utf-8") as file:
        for entry in log:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("Saved results/answers.md and data/answer_log.jsonl")


if __name__ == "__main__":
    main()
