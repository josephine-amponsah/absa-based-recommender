"""Offline evaluation of the ranking on hand-labelled queries.

    python eval/evaluate.py                 # sentences go through the query parser (end to end)
    python eval/evaluate.py --structured    # skip the parser, use the hand-written filters
    python eval/evaluate.py --no-reviews    # Phase 1 baseline: ignore review categories

Reports NDCG@5, precision@5 and recall@10 over the queries in eval/queries.json that have
labels (fill them with eval/label.py). It also reports how often the parser recovered the
hand-written region, budget and amenities.
"""
import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import config, db  # noqa: E402
from app.query_parser import parse  # noqa: E402
from app.recommender import recommend  # noqa: E402


def ndcg_at_k(ranked, relevant, k=5):
    dcg = sum(1 / math.log2(i + 2) for i, pid in enumerate(ranked[:k]) if pid in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def parser_agreement(queries):
    fields = {"region": 0, "max_price": 0, "amenities": 0}
    for q in queries:
        p = parse(q["text"])
        fields["region"] += p.region == q["region"]
        fields["max_price"] += (p.max_price or None) == q["max_price"]
        fields["amenities"] += set(p.amenities) == set(q["amenities"])
    return {k: v / len(queries) for k, v in fields.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--structured", action="store_true")
    ap.add_argument("--no-reviews", action="store_true")
    args = ap.parse_args()

    all_queries = json.loads((ROOT / "eval" / "queries.json").read_text())
    agreement = parser_agreement(all_queries)
    print("Parser agreement with hand-written filters (all queries): "
          + ", ".join(f"{k} {v:.0%}" for k, v in agreement.items()))

    queries = [q for q in all_queries if q["relevant"]]
    if not queries:
        print("No labelled queries yet. Run: python eval/label.py")
        return
    conn = db.connect()
    hotels, priors = db.fetch_hotels(conn), db.fetch_priors(conn)
    if args.no_reviews:
        config.W_REVIEWS, config.W_MATCH = 0.0, config.W_MATCH + config.W_REVIEWS

    rows = []
    for q in queries:
        if args.structured:
            prefs = dict(region=q["region"], max_price=q["max_price"], min_price=q.get("min_price"),
                         amenities=q["amenities"], aspects=[])
        else:
            p = parse(q["text"])
            prefs = dict(region=p.region, max_price=p.max_price, min_price=p.min_price,
                         amenities=p.amenities, aspects=p.aspects)
        res = recommend(hotels, priors=priors, k=10, **prefs)
        ranked = [h["place_id"] for h in res["matches"]]
        rel = set(q["relevant"])
        rows.append((ndcg_at_k(ranked, rel, 5), sum(pid in rel for pid in ranked[:5]) / 5,
                     sum(pid in rel for pid in ranked[:10]) / len(rel)))
    n = len(rows)
    print(f"Labelled queries: {n}")
    print(f"NDCG@5      {sum(r[0] for r in rows) / n:.3f}")
    print(f"Precision@5 {sum(r[1] for r in rows) / n:.3f}")
    print(f"Recall@10   {sum(r[2] for r in rows) / n:.3f}")


if __name__ == "__main__":
    main()
