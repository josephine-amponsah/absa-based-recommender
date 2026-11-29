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

from app import config, db  # noqa: E402
from app.vocab import UNKNOWN_BAND  # noqa: E402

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
                and (q["budget"] is None or h["price_band"] in (q["budget"], UNKNOWN_BAND))]
        print(f"\n{q['id']}: {q['region'] or 'any region'} | {q['budget'] or 'any budget'} | {', '.join(q['experience'])}")
        for i, h in enumerate(pool):
            print(f"  [{i}] {h['title']} ({h['price_band']}, {h['rating']}, {h['reviews_count']} reviews): {', '.join(h['amenities']) or '-'}")
        answer = input("Relevant numbers (comma-separated, blank to skip, q to stop): ").strip()
        if answer.lower() == "q":
            break
        if answer:
            q["relevant"] = [pool[int(x)]["place_id"] for x in answer.split(",") if x.strip().isdigit()]
            QUERIES.write_text(json.dumps(queries, indent=2))
    print("Saved to", QUERIES)


if __name__ == "__main__":
    main()
