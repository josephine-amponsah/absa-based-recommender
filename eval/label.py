"""Help label eval/queries.json by hand.

For each query that has no labels yet, prints every hotel that passes its filters
(not only the model's top results, so the labels are not biased towards the model).
Type the numbers of the hotels a traveller with that query would be happy with.

    python eval/label.py
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402

QUERIES = ROOT / "eval" / "queries.json"


def main():
    queries = json.loads(QUERIES.read_text())
    conn = db.connect()
    hotels = db.fetch_hotels(conn)
    for q in queries:
        if q["relevant"]:
            continue
        pool = [h for h in hotels
                if (q["region"] is None or h["region"] == q["region"])
                and (h["price"] is None or q["max_price"] is None or h["price"] <= q["max_price"])
                and (h["price"] is None or q.get("min_price") is None or h["price"] >= q["min_price"])]
        print(f"\n{q['id']}: {q['text']}")
        for i, h in enumerate(pool):
            price = f"${h['price']:.0f}" if h["price"] else "no price"
            praised = [c for c, e in h["aspects"].items() if e["pos"] + e["neg"] >= 2 and e["score"] >= 0.85]
            print(f"  [{i}] {h['title']} ({price}, {h['rating']}, {h['reviews_count']} reviews) "
                  f"amenities: {', '.join(h['amenities']) or '-'} | praised: {', '.join(praised) or '-'}")
        answer = input("Relevant numbers (comma-separated, blank to skip, q to stop): ").strip()
        if answer.lower() == "q":
            break
        if answer:
            q["relevant"] = [pool[int(x)]["place_id"] for x in answer.split(",") if x.strip().isdigit()]
            QUERIES.write_text(json.dumps(queries, indent=2))
    print("Saved to", QUERIES)


if __name__ == "__main__":
    main()
