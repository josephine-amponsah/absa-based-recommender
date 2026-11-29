"""Offline evaluation of the ranking on hand-labelled queries.

    python eval/evaluate.py

Reports NDCG@5, precision@5 and recall@10 over the queries in eval/queries.json that have
labels (fill them with eval/label.py). Phase 2 must beat the numbers this prints for Phase 1.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402
from app.recommender import recommend  # noqa: E402


def ndcg_at_k(ranked, relevant, k=5):
    dcg = sum(1 / math.log2(i + 2) for i, pid in enumerate(ranked[:k]) if pid in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def main():
    queries = [q for q in json.loads((ROOT / "eval" / "queries.json").read_text()) if q["relevant"]]
    if not queries:
        print("No labelled queries yet. Run: python eval/label.py")
        return
    hotels = db.fetch_hotels(db.connect())
    rows = []
    for q in queries:
        res = recommend(hotels, region=q["region"], budget=q["budget"], experience=q["experience"], k=10)
        ranked = [h["place_id"] for h in res["matches"]]
        rel = set(q["relevant"])
        rows.append((
            ndcg_at_k(ranked, rel, 5),
            sum(pid in rel for pid in ranked[:5]) / 5,
            sum(pid in rel for pid in ranked[:10]) / len(rel),
        ))
    n = len(rows)
    print(f"Labelled queries: {n}")
    print(f"NDCG@5      {sum(r[0] for r in rows) / n:.3f}")
    print(f"Precision@5 {sum(r[1] for r in rows) / n:.3f}")
    print(f"Recall@10   {sum(r[2] for r in rows) / n:.3f}")


if __name__ == "__main__":
    main()
