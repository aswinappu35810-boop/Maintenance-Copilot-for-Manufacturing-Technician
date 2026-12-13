"""Phase 3: score the three search methods on the 50 test questions.

  top-1 rate: how often the FIRST result is a right answer
  top-3 rate: how often a right answer is anywhere in the first 3 results

Run:  python evaluate.py
Prints the scores and saves them to results/retrieval.md
"""
import json
import sys
from pathlib import Path

from check_questions import is_answer
from search import load_searchers

ROOT = Path(__file__).parent
TYPES = ["code", "symptom", "procedure"]


def percent(hits, total):
    return f"{100 * hits / total:.0f}%" if total else "-"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    questions = json.loads((ROOT / "eval_questions.json").read_text(encoding="utf-8"))
    searchers = load_searchers()

    # scores[method][type] = [top-1 hits, top-3 hits, questions]
    scores = {name: {t: [0, 0, 0] for t in TYPES + ["all"]} for name in searchers}
    misses = {name: [] for name in searchers}

    for q in questions:
        for name, searcher in searchers.items():
            results = [section for section, _ in searcher.search(q["question"], k=3)]
            right = [any(is_answer(s, a) for a in q["answers"]) for s in results]
            top1 = bool(right) and right[0]
            top3 = any(right)
            for group in (q["type"], "all"):
                scores[name][group][0] += top1
                scores[name][group][1] += top3
                scores[name][group][2] += 1
            if not top3:
                first = results[0]["title"][:50] if results else "(nothing found)"
                misses[name].append(f"Q{q['id']} {q['question']}  ->  got: {first}")

    verified = sum(q["verified"] for q in questions)
    lines = [
        "# Retrieval results",
        "",
        f"{len(questions)} test questions, {verified} verified by hand.",
        "A result is right if it has the expected manual, page and fault code.",
        "",
        "| Method | Top-1 | Top-3 | Code top-3 | Symptom top-3 | Procedure top-3 |",
        "|---|---|---|---|---|---|",
    ]
    for name, groups in scores.items():
        row = [name, percent(groups["all"][0], groups["all"][2]), percent(groups["all"][1], groups["all"][2])]
        row += [percent(groups[t][1], groups[t][2]) for t in TYPES]
        lines.append("| " + " | ".join(row) + " |")
    for name, items in misses.items():
        lines += ["", f"## {name}: not in top 3 ({len(items)})", ""]
        lines += [f"- {item}" for item in items]

    report = "\n".join(lines) + "\n"
    print(report)
    out = ROOT / "results" / "retrieval.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
