"""Checks keyword and hybrid search on made-up sections.

No embedding model is needed: a fake one stands in for it.
Run:  python test_search.py
"""
from search import (
    HybridSearch, KeywordSearch, SmartSearch,
    detect_manual, expand_query, find_codes, tokenize,
)

MANUALS = [
    {"name": "Sample", "aliases": ["acs355"]},
    {"name": "Other", "aliases": ["fc 51"]},
]

SECTIONS = [
    {"id": 1, "manual": "Sample", "title": "Fault 0004: SHORT CIRC", "fault_code": "0004",
     "text": "Fault 0004 short circuit. Check motor cable insulation."},
    {"id": 2, "manual": "Sample", "title": "Fault 0003: DEV OVERTEMP", "fault_code": "0003",
     "text": "Fault 0003 drive temperature too high. Check the fan."},
    {"id": 3, "manual": "Sample", "title": "Safety", "fault_code": None,
     "text": "Disconnect power and wait 5 minutes before work."},
]


class FakeEmbeddingSearch:
    """Pretends to understand meaning: always ranks section 2 first."""

    def search(self, query, k=5):
        order = [SECTIONS[1], SECTIONS[2], SECTIONS[0]]
        return [(section, 0.9) for section in order[:k]]


def main():
    assert tokenize("Fault 0004, ACS355") == ["fault", "0004", "acs355"]

    keyword = KeywordSearch(SECTIONS)
    top = keyword.search("fault 0004")
    assert top[0][0]["id"] == 1, top
    assert keyword.search("banana") == []  # no word matches, no results

    # Keyword finds sections 1 and 2 (in either order). The fake embedding
    # ranks section 2 first. Section 2 is near the top of both lists,
    # so it wins overall. Section 3 comes only from the embedding list.
    hybrid = HybridSearch(keyword, FakeEmbeddingSearch())
    ids = [section["id"] for section, _ in hybrid.search("fault 0004 temperature")]
    # (Keyword: section 1 has "0004", section 2 has "temperature".)
    assert ids[0] == 2, ids
    assert set(ids) == {1, 2, 3}, ids

    # Improved search helpers.
    assert find_codes("ACS355 fault 0004") == {4}
    assert find_codes("panel shows A5011") == {5011}
    assert find_codes("FC 51 alarm 14, 4-20 mA signal") == {14}  # not 51, 4 or 20
    assert find_codes("fault code 0012") == {12}
    assert detect_manual("ACS355 trips", MANUALS) == "Sample"
    assert detect_manual("FC 51 alarm 4", MANUALS) == "Other"
    assert detect_manual("motor trips", MANUALS) is None
    assert "deceleration" in expand_query("trips when slowing down", {"slowing down": "deceleration"})

    # Exact code goes first, even though the fake embedding prefers section 2.
    sections = SECTIONS + [
        {"id": 4, "manual": "Other", "title": "Alarm 4", "fault_code": "4",
         "text": "Alarm 4 mains phase loss."},
    ]
    smart = SmartSearch(sections, KeywordSearch(sections), FakeEmbeddingSearch(), MANUALS, {})
    results = smart.search("ACS355 fault 4")
    assert results[0][0]["id"] == 1, results     # code 0004 from the named manual
    assert all(s["manual"] == "Sample" for s, _ in results)  # "Other" left out
    print("All checks passed.")


if __name__ == "__main__":
    main()
