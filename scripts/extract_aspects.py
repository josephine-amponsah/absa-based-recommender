"""Score every hotel on the review categories in app/aspects.py.

Two ways to get aspect mentions out of the reviews:

  pyabsa  Re-use data/absa-result.json (the PyABSA ATEPC output already in the repo). Each extracted
          term is mapped to a category with the word lists in app/aspects.py. Free, offline.
  llm     Ask Claude to read each review and return {category, term, sentiment, evidence} using the
          fixed categories. Needs ANTHROPIC_API_KEY. Results are cached in data/aspects_llm.jsonl,
          so each review is only ever sent once and a crashed run resumes where it stopped.

Usage (after scripts/build_db.py):
    python scripts/extract_aspects.py                    # auto: LLM cache if present, else PyABSA
    python scripts/extract_aspects.py --backend pyabsa
    ANTHROPIC_API_KEY=... python scripts/extract_aspects.py --backend llm --limit 50   # try a few first
    ANTHROPIC_API_KEY=... python scripts/extract_aspects.py --backend llm               # all reviews

Writes three tables into the SQLite database:
  review_aspects  one row per mention
  aspect_priors   catalogue-wide positive share per category
  hotel_aspects   per hotel and category: counts, smoothed score and a quote for explanations
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.aspects import CATEGORIES, OVERALL, category_for_term  # noqa: E402

DEFAULT_DB = ROOT / "data" / "hotels.db"
PYABSA_RESULTS = ROOT / "data" / "absa-result.json"
LLM_CACHE = ROOT / "data" / "aspects_llm.jsonl"

# Smoothing strength: a hotel's score starts at the catalogue average for the category and moves
# towards its own positive share as mentions accumulate (half-way at this many mentions).
PRIOR_STRENGTH = 5

SENTIMENTS = ("pos", "neu", "neg")
_PYABSA_SENTIMENT = {"Positive": "pos", "Neutral": "neu", "Negative": "neg"}

SCHEMA = """
DROP TABLE IF EXISTS review_aspects;
DROP TABLE IF EXISTS aspect_priors;
DROP TABLE IF EXISTS hotel_aspects;
CREATE TABLE review_aspects (
    review_id  INTEGER NOT NULL REFERENCES reviews(review_id),
    place_id   TEXT NOT NULL,
    category   TEXT NOT NULL,
    term       TEXT,
    sentiment  TEXT NOT NULL CHECK (sentiment IN ('pos','neu','neg')),
    confidence REAL,
    evidence   TEXT,
    source     TEXT NOT NULL
);
CREATE TABLE aspect_priors (category TEXT PRIMARY KEY, pos_share REAL NOT NULL);
CREATE TABLE hotel_aspects (
    place_id  TEXT NOT NULL,
    category  TEXT NOT NULL,
    pos INTEGER NOT NULL, neg INTEGER NOT NULL, neu INTEGER NOT NULL,
    mentions  INTEGER NOT NULL,
    pos_share REAL,
    score     REAL NOT NULL,
    quote_pos TEXT,
    quote_neg TEXT,
    PRIMARY KEY (place_id, category)
);
CREATE INDEX idx_review_aspects_place ON review_aspects(place_id, category);
"""


# --- helpers ----------------------------------------------------------------------------

def _key(text: str) -> str:
    """Letters-only prefix, used to match PyABSA's cleaned sentences back to the original reviews."""
    return re.sub(r"[^a-z]", "", text.lower())[:40]


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def _snippet(text: str, term: str | None, limit: int = 200) -> str | None:
    """The sentence of the original review that mentions the term, trimmed for display."""
    sentences = [s for s in re.split(r"(?<=[.!?\n])\s+", text.strip()) if s.strip()] or [text]
    if term:
        chosen = next((s for s in sentences if term.lower() in s.lower()), None)
        if chosen is None:
            # Term not found verbatim (PyABSA cleans text): only quote one-sentence reviews.
            if len(sentences) > 1:
                return None
            chosen = sentences[0]
    else:
        chosen = sentences[0] if len(sentences) == 1 else text
    chosen = " ".join(chosen.split())
    return chosen if len(chosen) <= limit else chosen[: limit - 1].rsplit(" ", 1)[0] + "…"


def load_reviews(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT review_id, place_id, text FROM reviews ORDER BY review_id").fetchall()
    return [{"review_id": r[0], "place_id": r[1], "text": r[2]} for r in rows]


# --- backend 1: existing PyABSA output ------------------------------------------------------

def mentions_from_pyabsa(reviews: list[dict], path: Path = PYABSA_RESULTS) -> list[dict]:
    by_key = {}
    for r in reviews:
        by_key.setdefault(_key(r["text"]), r)
    mentions, unmatched = [], 0
    for row in json.loads(path.read_text()):
        review = by_key.get(_key(row["sentence"]))
        if review is None:
            unmatched += 1
            continue
        confidences = row.get("confidence") or [None] * len(row["aspect"])
        for term, sentiment, conf in zip(row["aspect"], row["sentiment"], confidences):
            category = category_for_term(term)
            if category is None or sentiment not in _PYABSA_SENTIMENT:
                continue
            mentions.append({
                "review_id": review["review_id"], "place_id": review["place_id"], "category": category,
                "term": term.strip(), "sentiment": _PYABSA_SENTIMENT[sentiment], "confidence": conf,
                "evidence": _snippet(review["text"], term.strip()), "source": "pyabsa",
            })
    print(f"PyABSA: {len(mentions)} mentions kept; {unmatched} sentences not linked to a stored review")
    return mentions


# --- backend 2: LLM structured extraction ----------------------------------------------------

LLM_TOOL = {
    "name": "record_aspects",
    "description": "Record the aspects each hotel review talks about and the sentiment towards each.",
    "input_schema": {
        "type": "object",
        "properties": {
            "reviews": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "review_id": {"type": "integer"},
                        "aspects": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "category": {"type": "string", "enum": [*CATEGORIES, OVERALL]},
                                    "term": {"type": "string", "description": "The word or phrase the reviewer used"},
                                    "sentiment": {"type": "string", "enum": list(SENTIMENTS)},
                                    "evidence": {"type": "string", "description": "Short exact quote from the review"},
                                },
                                "required": ["category", "term", "sentiment", "evidence"],
                            },
                        },
                    },
                    "required": ["review_id", "aspects"],
                },
            }
        },
        "required": ["reviews"],
    },
}

LLM_SYSTEM = (
    "You extract aspect-based sentiment from Google reviews of hotels and resorts in Ghana. "
    "For every review, list each thing the reviewer comments on, assign it to exactly one category, "
    "and give its sentiment (pos, neu or neg). Categories:\n"
    + "\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items())
    + f"\n- {OVERALL}: the stay or the place in general, with no specific aspect\n"
    "Rules: only record what the review actually says; do not infer. Reviews may be in English, "
    "Ghanaian Pidgin, Twi, French or other languages: understand them, but quote evidence exactly as written. "
    "Ignore emoji. A review with no opinion gets an empty aspects list. Always call record_aspects."
)


def _read_cache(path: Path) -> dict[int, dict]:
    cache = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                cache[item["review_id"]] = item
    return cache


def _valid(aspect: dict) -> bool:
    return aspect.get("category") in (*CATEGORIES, OVERALL) and aspect.get("sentiment") in SENTIMENTS


def run_llm(reviews: list[dict], cache_path: Path = LLM_CACHE, model: str | None = None,
            batch_size: int = 15, limit: int | None = None, client=None) -> None:
    """Send reviews not yet in the cache to Claude, appending results to the cache file."""
    model = model or os.getenv("ASPECT_MODEL", "claude-haiku-5-5")
    if client is None:
        try:
            import anthropic
        except ImportError:
            sys.exit("Install the SDK first: pip install anthropic")
        if not os.getenv("ANTHROPIC_API_KEY"):
            sys.exit("Set ANTHROPIC_API_KEY to use --backend llm")
        client = anthropic.Anthropic()

    cache = _read_cache(cache_path)
    todo = [r for r in reviews if cache.get(r["review_id"], {}).get("text_hash") != _hash(r["text"])]
    if limit is not None:
        todo = todo[:limit]
    print(f"LLM: {len(cache)} reviews cached, {len(todo)} to send with {model}")

    with cache_path.open("a", encoding="utf-8") as out:
        for start in range(0, len(todo), batch_size):
            batch = todo[start:start + batch_size]
            payload = "\n\n".join(f"<review id=\"{r['review_id']}\">\n{r['text']}\n</review>" for r in batch)
            for attempt in range(4):
                try:
                    response = client.messages.create(
                        model=model, max_tokens=4096, system=LLM_SYSTEM, tools=[LLM_TOOL],
                        tool_choice={"type": "tool", "name": "record_aspects"},
                        messages=[{"role": "user", "content": payload}],
                    )
                    break
                except Exception as exc:  # rate limits, timeouts
                    wait = 2 ** attempt * 5
                    print(f"  batch {start}: {exc!r}; retrying in {wait}s")
                    time.sleep(wait)
            else:
                print(f"  batch {start}: giving up, will retry on the next run")
                continue
            tool_input = next((b.input for b in response.content if getattr(b, "type", "") == "tool_use"), {})
            returned = {item.get("review_id"): item.get("aspects", []) for item in tool_input.get("reviews", [])}
            for r in batch:
                aspects = [a for a in returned.get(r["review_id"], []) if _valid(a)]
                out.write(json.dumps({"review_id": r["review_id"], "text_hash": _hash(r["text"]),
                                      "model": model, "aspects": aspects}) + "\n")
            out.flush()
            print(f"  {min(start + batch_size, len(todo))}/{len(todo)} reviews done")


def mentions_from_llm_cache(reviews: list[dict], cache_path: Path = LLM_CACHE) -> list[dict]:
    cache = _read_cache(cache_path)
    mentions = []
    for r in reviews:
        item = cache.get(r["review_id"])
        if not item or item.get("text_hash") != _hash(r["text"]):
            continue
        for a in item["aspects"]:
            if _valid(a):
                mentions.append({
                    "review_id": r["review_id"], "place_id": r["place_id"], "category": a["category"],
                    "term": a.get("term"), "sentiment": a["sentiment"], "confidence": None,
                    "evidence": _snippet(a.get("evidence") or r["text"], None), "source": "llm",
                })
    print(f"LLM cache: {len(mentions)} mentions from {sum(1 for r in reviews if r['review_id'] in cache)} reviews")
    return mentions


# --- aggregation ------------------------------------------------------------------------

def _pick_quote(candidates: list[dict]) -> str | None:
    """Prefer confident, mid-length quotes that read well on a card."""
    good = [c for c in candidates if c["evidence"] and 30 <= len(c["evidence"]) <= 200]
    pool = good or [c for c in candidates if c["evidence"]]
    if not pool:
        return None
    best = max(pool, key=lambda c: ((c["confidence"] or 0.9), -abs(len(c["evidence"]) - 110)))
    return best["evidence"]


def aggregate(conn: sqlite3.Connection, mentions: list[dict]) -> dict:
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO review_aspects VALUES (:review_id,:place_id,:category,:term,:sentiment,:confidence,:evidence,:source)",
        mentions,
    )
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for m in mentions:
        groups[(m["place_id"], m["category"])].append(m)

    totals = defaultdict(lambda: [0, 0])  # category -> [pos, neg]
    for (_, cat), ms in groups.items():
        totals[cat][0] += sum(m["sentiment"] == "pos" for m in ms)
        totals[cat][1] += sum(m["sentiment"] == "neg" for m in ms)
    priors = {cat: (p / (p + n) if p + n else 0.8) for cat, (p, n) in totals.items()}
    for cat in [*CATEGORIES, OVERALL]:
        priors.setdefault(cat, 0.8)
    conn.executemany("INSERT INTO aspect_priors VALUES (?, ?)", sorted(priors.items()))

    rows = []
    for (pid, cat), ms in groups.items():
        pos = sum(m["sentiment"] == "pos" for m in ms)
        neg = sum(m["sentiment"] == "neg" for m in ms)
        neu = sum(m["sentiment"] == "neu" for m in ms)
        share = pos / (pos + neg) if pos + neg else None
        score = (pos + PRIOR_STRENGTH * priors[cat]) / (pos + neg + PRIOR_STRENGTH)
        rows.append((pid, cat, pos, neg, neu, len(ms), share, round(score, 4),
                     _pick_quote([m for m in ms if m["sentiment"] == "pos"]),
                     _pick_quote([m for m in ms if m["sentiment"] == "neg"])))
    conn.executemany("INSERT INTO hotel_aspects VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    return {"mentions": len(mentions), "hotel_categories": len(rows),
            "hotels": len({r[0] for r in rows})}


def _auto_backend(reviews: list[dict]) -> str:
    """Use the LLM cache once it covers at least 90% of reviews, otherwise the PyABSA output."""
    if LLM_CACHE.exists():
        cached = _read_cache(LLM_CACHE)
        if reviews and sum(r["review_id"] in cached for r in reviews) >= 0.9 * len(reviews):
            return "llm-cache"
    return "pyabsa" if PYABSA_RESULTS.exists() else "none"


def run(db_path: Path = DEFAULT_DB, backend: str = "auto", **llm_kwargs) -> dict:
    conn = sqlite3.connect(db_path)
    reviews = load_reviews(conn)
    if backend == "auto":
        backend = _auto_backend(reviews)
    if backend == "llm":
        run_llm(reviews, **llm_kwargs)
        mentions = mentions_from_llm_cache(reviews, llm_kwargs.get("cache_path", LLM_CACHE))
    elif backend == "llm-cache":
        mentions = mentions_from_llm_cache(reviews)
    elif backend == "pyabsa":
        mentions = mentions_from_pyabsa(reviews)
    else:
        print("No aspect source found (data/absa-result.json or data/aspects_llm.jsonl); scores left empty")
        mentions = []
    stats = aggregate(conn, mentions)
    conn.close()
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--backend", choices=["auto", "pyabsa", "llm"], default="auto")
    parser.add_argument("--limit", type=int, default=None, help="LLM only: send at most this many new reviews")
    parser.add_argument("--batch-size", type=int, default=15)
    parser.add_argument("--model", default=None, help="LLM only (default: $ASPECT_MODEL or claude-haiku-5-5)")
    args = parser.parse_args()
    kwargs = {"limit": args.limit, "batch_size": args.batch_size, "model": args.model} if args.backend == "llm" else {}
    stats = run(args.db, args.backend, **kwargs)
    print(f"Wrote {stats['mentions']} mentions; {stats['hotel_categories']} hotel-category scores "
          f"for {stats['hotels']} hotels")


if __name__ == "__main__":
    main()
