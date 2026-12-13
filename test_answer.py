"""Checks answer.py with a fake Claude and made-up sections.

No API key, no real manuals and no embedding model are needed.
Run:  python test_answer.py
"""
from answer import answer_question
from search import KeywordSearch, SmartSearch

MANUALS = [{
    "name": "Sample",
    "aliases": ["acs355"],
    "safety_sections": [{"title": "Electrical safety", "pages": [18]}],
}]
SECTIONS = [
    {"id": 1, "manual": "Sample", "title": "Fault 0004: SHORT CIRC", "fault_code": "0004",
     "chapter": "Fault tracing", "page_start": 360, "page_end": 360,
     "text": "Fault 0004: SHORT CIRC\nCAUSE: Damaged motor or motor cable. | "
             "WHAT TO DO: Check motor and cable insulation."},
    {"id": 2, "manual": "Sample", "title": "Electrical safety", "fault_code": None,
     "chapter": "Safety", "page_start": 18, "page_end": 18,
     "text": "Electrical safety\nAfter disconnecting the input power, always wait for 5 minutes\n"
             "to let the intermediate circuit capacitors discharge."},
]


class FakeEmbedding:
    def __init__(self, similarity):
        self.similarity = similarity

    def search(self, query, k=5):
        return [(SECTIONS[0], self.similarity)][:k]


def make_searchers(similarity=0.8):
    keyword = KeywordSearch(SECTIONS)
    embedding = FakeEmbedding(similarity)
    return {
        "embedding": embedding,
        "improved": SmartSearch(SECTIONS, keyword, embedding, MANUALS, {}),
    }


def fake_claude(reply):
    """A stand-in for Claude that always gives `reply` and records the call."""
    calls = []

    def ask(question, sources_text):
        calls.append(sources_text)
        return reply

    return ask, calls


def find_source(sources_text, title):
    """The [S..] number Claude would see for a section title."""
    for block in sources_text.split("\n\n[S"):
        if title in block:
            return int(block.lstrip("[S").split("]")[0])
    raise AssertionError(f"{title} not given to Claude")


def main():
    # 1. A good answer: quotes copied exactly, safety section added automatically.
    def good_claude(question, sources_text):
        fault = find_source(sources_text, "SHORT CIRC")
        safety = find_source(sources_text, "Electrical safety")
        return {
            "match": True,
            "fault": "Fault 0004 SHORT CIRC",
            "safety_checks": [
                {"quote": "always wait for 5 minutes to let the intermediate circuit capacitors discharge",
                 "source": safety},                                      # spans a line break: still found
                {"quote": "Wear rubber gloves.", "source": safety},      # invented: must be removed
            ],
            "steps": [{"cause": "Damaged motor or motor cable.",
                       "action": "Check motor and cable insulation.", "source": fault}],
        }

    result = answer_question("ACS355 fault 0004", make_searchers(), good_claude, MANUALS)
    assert result["status"] == "answer", result
    assert len(result["safety_checks"]) == 1
    assert "5 minutes" in result["safety_checks"][0]["text"]
    assert result["dropped"] == 1
    assert result["steps"][0]["action"] == "Check motor and cable insulation."
    assert [s["page"] for s in result["sources"]] == [18, 360]   # pages from our data

    # 2. Claude says the sections don't fit.
    ask, _ = fake_claude({"match": False, "fault": "", "safety_checks": [], "steps": []})
    result = answer_question("ACS355 motor makes a noise", make_searchers(), ask, MANUALS)
    assert result["status"] == "no_match", result

    # 3. Everything Claude wrote is invented: nothing survives, so no answer.
    ask, _ = fake_claude({"match": True, "fault": "X", "safety_checks": [],
                          "steps": [{"cause": "Bad luck.", "action": "Hit it.", "source": 1}]})
    result = answer_question("ACS355 fault 0004", make_searchers(), ask, MANUALS)
    assert result["status"] == "no_match", result

    # 4. A fault code that no manual has: Claude is never asked.
    ask, calls = fake_claude({})
    result = answer_question("ACS355 fault 0099", make_searchers(), ask, MANUALS)
    assert result["status"] == "no_match" and not calls, result

    # 5. Off-topic question (low similarity): Claude is never asked.
    ask, calls = fake_claude({})
    result = answer_question("how do I bake bread", make_searchers(similarity=0.4), ask, MANUALS)
    assert result["status"] == "no_match" and not calls, result

    # 6. Cause and action from different table rows get split apart.
    from answer import fix_pairs
    row_source = {"fault_code": "0004", "text": "Fault 0004\n"
                  "CAUSE: Short-circuit in motor cable.\n"
                  "CAUSE: Damaged motor cable. | WHAT TO DO: Check cable insulation."}
    steps = fix_pairs([
        {"cause": "Short-circuit in motor cable.", "action": "Check cable insulation.", "source": row_source},
        {"cause": "Damaged motor cable.", "action": "Check cable insulation.", "source": row_source},
    ])
    assert [(s["cause"], s["action"]) for s in steps] == [
        ("Short-circuit in motor cable.", ""),                       # wrong pair: cause kept alone
        ("Damaged motor cable.", "Check cable insulation."),         # right pair kept
    ], steps

    # 7. A table row copied with ":" between the cells still counts as word for word.
    from answer import is_in_source
    table = {"text": "Maintenance | Interval\nReplacement of the cooling fan (frame sizes R1...R4) | Every three years"}
    assert is_in_source("Replacement of the cooling fan (frame sizes R1...R4): Every three years", table)
    assert not is_in_source("Replacement of the cooling fan: Every two years", table)

    # 8. A safety question: the steps only repeat the safety checks, so each line
    #    is shown once, in the safety checks, and that is the answer.
    def safety_llm(question, sources_text):
        safety = find_source(sources_text, "Electrical safety")
        quote = "always wait for 5 minutes"
        return {"match": True, "fault": "",
                "safety_checks": [{"quote": quote, "source": safety}],
                "steps": [{"cause": "", "action": quote, "source": safety}]}

    result = answer_question("ACS355 fault 0004", make_searchers(), safety_llm, MANUALS)
    assert result["status"] == "answer" and result["steps"] == [], result
    assert len(result["safety_checks"]) == 1

    # 9. The LLM service fails (no internet, rate limit): a clear error, no crash.
    def broken_llm(question, sources_text):
        raise RuntimeError("429 rate limit")

    result = answer_question("ACS355 fault 0004", make_searchers(), broken_llm, MANUALS)
    assert result["status"] == "error" and "429" in result["reason"], result

    print("All checks passed.")


if __name__ == "__main__":
    main()
