"""Helps you verify the test questions in eval_questions.json.

For each question it prints the section(s) marked as the right answer.
Open the PDF at that page and check that the section really answers it.
When it does, set "verified": true for that question in eval_questions.json.

Run:  python check_questions.py        (all questions)
      python check_questions.py 22     (only question 22)
"""
import json
import sys
from pathlib import Path

from search import load_sections

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).parent


def is_answer(section, answer):
    """True if this section is the answer: same manual, page and fault code."""
    return (
        section["manual"].startswith(answer["manual"])
        and section["page_start"] <= answer["page"] <= section["page_end"]
        and answer.get("fault_code") in (None, section["fault_code"])
    )


def main():
    questions = json.loads((ROOT / "eval_questions.json").read_text(encoding="utf-8"))
    sections = load_sections()
    only = int(sys.argv[1]) if len(sys.argv) > 1 else None

    problems = 0
    for q in questions:
        if only and q["id"] != only:
            continue
        mark = "verified" if q["verified"] else "NOT verified yet"
        print(f"\n=== Q{q['id']} ({q['type']}, {mark}): {q['question']}")
        for answer in q["answers"]:
            matches = [s for s in sections if is_answer(s, answer)]
            code = f" code {answer['fault_code']}" if answer.get("fault_code") else ""
            print(f"  Answer: {answer['manual']} PDF page {answer['page']}{code}")
            if not matches:
                print("    !! No section matches this answer. Fix it.")
                problems += 1
            for section in matches[:2]:
                preview = section["text"][:300].replace("\n", " / ")
                print(f"    {preview}")
    print(f"\n{problems} answer(s) with no matching section.")


if __name__ == "__main__":
    main()
