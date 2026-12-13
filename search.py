"""Phase 2: three ways to search the manual sections.

  keyword   - BM25. Scores sections by matching words. Rare words (like a
              fault code) count more than common ones. Good for "0004".
  embedding - Sentence Transformers + Chroma. Turns text into numbers that
              capture meaning, so "motor too hot" can find "overtemperature".
  hybrid    - takes both result lists and merges them (Reciprocal Rank Fusion).
  improved  - hybrid plus fixes for the weak spots found in Phase 3
              (see SmartSearch below).

Run:  python search.py "ACS355 fault 0004"
The first run builds the embedding index (a few minutes). Later runs reuse it.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

# Hide a harmless Windows warning from the model download cache.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).parent
SECTIONS_FILE = ROOT / "data" / "sections.jsonl"
CHROMA_DIR = ROOT / "data" / "chroma"

MODEL_NAME = "BAAI/bge-small-en-v1.5"  # small, free embedding model; reads up to ~512 words
# bge models search better when a question starts with this sentence.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

POOL = 50   # how many results each method hands to hybrid search
RRF_K = 60  # the usual setting for Reciprocal Rank Fusion


def load_sections(path=SECTIONS_FILE):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def index_text(section):
    """The text we search. The manual name is added so "ACS355" can match."""
    return f"{section['manual']}\n{section['text']}"


def tokenize(text):
    """Split text into lowercase words for BM25.

    Numbers stay exactly as written: "0004" must not match "bit 4".
    """
    return re.findall(r"[a-z0-9]+", text.lower())


class KeywordSearch:
    def __init__(self, sections):
        from rank_bm25 import BM25Okapi

        self.sections = sections
        self.bm25 = BM25Okapi([tokenize(index_text(s)) for s in sections])

    def search(self, query, k=5):
        """Return the k best (section, score) pairs. Score 0 means no word matched."""
        scores = self.bm25.get_scores(tokenize(query))
        best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [(self.sections[i], float(scores[i])) for i in best if scores[i] > 0]


class EmbeddingSearch:
    def __init__(self, sections):
        import chromadb
        from chromadb.config import Settings
        from sentence_transformers import SentenceTransformer

        self.sections = {str(s["id"]): s for s in sections}
        self.model = SentenceTransformer(MODEL_NAME)

        client = chromadb.PersistentClient(
            path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False)
        )
        # A fingerprint of the sections and model. If either changes,
        # the saved index is out of date and we build it again.
        texts = [index_text(s) for s in sections]
        fingerprint = hashlib.sha256(
            (MODEL_NAME + json.dumps(texts)).encode("utf-8")
        ).hexdigest()[:16]

        self.collection = client.get_or_create_collection("sections")
        if (self.collection.metadata or {}).get("fingerprint") != fingerprint:
            client.delete_collection("sections")
            self.collection = client.create_collection(
                "sections", metadata={"fingerprint": fingerprint}
            )
            self.build(sections, texts)

    def build(self, sections, texts):
        print("Building the embedding index. This happens only once...")
        vectors = self.model.encode(
            texts, normalize_embeddings=True, batch_size=32, show_progress_bar=True
        )
        ids = [str(s["id"]) for s in sections]
        for start in range(0, len(ids), 500):  # Chroma accepts limited batch sizes
            end = start + 500
            self.collection.add(ids=ids[start:end], embeddings=vectors[start:end].tolist())

    def search(self, query, k=5):
        """Return the k best (section, similarity) pairs. Similarity is 0 to 1."""
        vector = self.model.encode([QUERY_PREFIX + query], normalize_embeddings=True)
        result = self.collection.query(query_embeddings=vector.tolist(), n_results=k)
        hits = []
        for section_id, distance in zip(result["ids"][0], result["distances"][0]):
            # Chroma gives squared distance. For length-1 vectors,
            # cosine similarity = 1 - distance / 2.
            hits.append((self.sections[section_id], 1 - distance / 2))
        return hits


class HybridSearch:
    """Reciprocal Rank Fusion: a section gets 1 / (60 + rank) from each list.

    A section near the top of both lists gets the highest total.
    Ranks are used, not scores, because BM25 and embedding scores
    are on different scales.
    """

    def __init__(self, keyword, embedding):
        self.methods = [keyword, embedding]

    def search(self, query, k=5):
        totals, sections = {}, {}
        for method in self.methods:
            for rank, (section, _) in enumerate(method.search(query, POOL), start=1):
                totals[section["id"]] = totals.get(section["id"], 0) + 1 / (RRF_K + rank)
                sections[section["id"]] = section
        best = sorted(totals, key=totals.get, reverse=True)[:k]
        return [(sections[i], totals[i]) for i in best]


# ---------------------------------------------------------------------------
# Improved search: hybrid plus four fixes for the weak spots found in Phase 3.
# ---------------------------------------------------------------------------

# A number right after a word like "fault" or "alarm": "fault 0004", "alarm 14",
# "fault code 0012". An optional letter is allowed: "alarm A2001".
CODE_AFTER_WORD = re.compile(
    r"\b(?:fault|alarm|warning|error|trip|code)s?(?:\s+code)?\s*[#:]?\s*[a-z]?(\d{1,4})\b",
    re.IGNORECASE,
)
# A code the display shows with a letter in front: "A5011", "F0004".
CODE_WITH_LETTER = re.compile(r"\b[afw](\d{3,4})\b", re.IGNORECASE)

BIG_POOL = 100           # the improved search looks further down each list
LOW_PRIORITY_FACTOR = 0.5  # score multiplier for parameter-list chapters


def find_codes(query):
    """Return the fault codes in a question, as numbers: "fault 0004" -> {4}."""
    found = CODE_AFTER_WORD.findall(query) + CODE_WITH_LETTER.findall(query)
    return {int(code) for code in found}


def detect_manual(query, manuals):
    """Return the manual name if the question names exactly one drive."""
    text = query.lower()
    named = [
        m["name"] for m in manuals
        if any(re.search(rf"\b{re.escape(alias)}\b", text) for alias in m.get("aliases", []))
    ]
    return named[0] if len(named) == 1 else None


def expand_query(query, glossary):
    """Add manual words for shop-floor words: "slowing down" adds "deceleration"."""
    text = query.lower()
    extra = [
        manual_words for phrase, manual_words in glossary.items()
        if not phrase.startswith("_") and re.search(rf"\b{re.escape(phrase)}\b", text)
    ]
    return " ".join([query] + extra)


class SmartSearch:
    """Hybrid search with four fixes:

    1. Exact fault code: if the question has a code ("fault 0004", "A5011"),
       the section with that exact code goes first.
    2. Drive name: if the question names one drive ("ACS355", "FC 51"),
       sections from other manuals are left out.
    3. Glossary: shop-floor words get the manual's words added
       ("slowing down" -> "deceleration"), see glossary.json.
    4. Parameter lists: long parameter tables mention many common words
       ("motor", "fault", "stop") but rarely hold a repair procedure.
       Chapters listed as "low_priority_chapters" in manuals.json
       get their score halved so they rank lower.
    """

    def __init__(self, sections, keyword, embedding, manuals, glossary):
        self.sections = sections
        self.methods = [keyword, embedding]
        self.manuals = manuals
        self.glossary = glossary
        self.low_priority = {
            (m["name"], chapter) for m in manuals for chapter in m.get("low_priority_chapters", [])
        }

    def search(self, query, k=5, manual=None):
        """manual: a manual name to search only that manual (the app's drive
        picker). Without it, the drive is guessed from the question."""
        manual = manual or detect_manual(query, self.manuals)
        codes = find_codes(query)

        def allowed(section):
            return manual is None or section["manual"] == manual

        # Fix 1: exact code matches.
        exact = [
            s for s in self.sections
            if s["fault_code"] and int(s["fault_code"]) in codes and allowed(s)
        ]

        # Fixes 2-4 on top of the normal hybrid search.
        expanded = expand_query(query, self.glossary)
        totals, by_id = {}, {}
        for method in self.methods:
            rank = 0
            for section, _ in method.search(expanded, BIG_POOL):
                if not allowed(section):
                    continue
                rank += 1
                score = 1 / (RRF_K + rank)
                if (section["manual"], section.get("chapter")) in self.low_priority:
                    score *= LOW_PRIORITY_FACTOR
                totals[section["id"]] = totals.get(section["id"], 0) + score
                by_id[section["id"]] = section
        ranked = sorted(totals, key=totals.get, reverse=True)

        results = [(s, 1.0) for s in exact]  # 1.0 marks an exact code match
        exact_ids = {s["id"] for s in exact}
        results += [(by_id[i], totals[i]) for i in ranked if i not in exact_ids]
        return results[:k]


def load_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def load_searchers():
    """Load the sections and build all four search methods.

    The first three are the plain baseline methods. "improved" is
    hybrid search with the fixes described in SmartSearch.
    """
    sections = load_sections()
    keyword = KeywordSearch(sections)
    embedding = EmbeddingSearch(sections)
    return {
        "keyword": keyword,
        "embedding": embedding,
        "hybrid": HybridSearch(keyword, embedding),
        "improved": SmartSearch(
            sections, keyword, embedding, load_json("manuals.json"), load_json("glossary.json")
        ),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    query = " ".join(sys.argv[1:]) or "motor overheating"
    searchers = load_searchers()
    print(f'\nQuery: "{query}"')
    for name, searcher in searchers.items():
        print(f"\n{name.upper()}")
        for rank, (section, score) in enumerate(searcher.search(query, k=3), start=1):
            manual = section["manual"].split()[0]  # "ABB" or "Danfoss"
            print(f"  {rank}. [{score:.3f}] {manual} p{section['page_start']}  {section['title'][:70]}")


if __name__ == "__main__":
    main()
