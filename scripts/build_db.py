"""Build the SQLite database the app reads from the scraped JSON and CSV files.

Usage (from the repo root):
    python scripts/build_db.py                  # writes data/hotels.db
    python scripts/build_db.py --db /tmp/x.db   # another location

It is safe to re-run: the database is rebuilt from scratch each time.
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.vocab import canonical_amenity, price_band, resolve_region  # noqa: E402

SCHEMA = """
CREATE TABLE hotels (
    place_id      TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    city          TEXT,
    region        TEXT NOT NULL,
    category      TEXT,
    phone         TEXT,
    website       TEXT,
    price         REAL,
    price_band    TEXT NOT NULL,
    rating        REAL,
    reviews_count INTEGER NOT NULL DEFAULT 0,
    latitude      REAL,
    longitude     REAL,
    image_urls    TEXT NOT NULL DEFAULT '[]'   -- JSON list
);

CREATE TABLE hotel_amenities (
    place_id TEXT NOT NULL REFERENCES hotels(place_id),
    amenity  TEXT NOT NULL,
    PRIMARY KEY (place_id, amenity)
);

CREATE TABLE reviews (
    review_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    place_id     TEXT NOT NULL REFERENCES hotels(place_id),
    published_at TEXT,
    rating       REAL,
    text         TEXT NOT NULL
);

CREATE INDEX idx_hotels_region_band ON hotels(region, price_band);
CREATE INDEX idx_amenities_amenity ON hotel_amenities(amenity);
CREATE INDEX idx_reviews_place ON reviews(place_id);
"""


def _parse_images(raw) -> list[str]:
    """hotel-facts.json stores images as a Python-literal string: "{'images': [...]}"."""
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        value = ast.literal_eval(raw) if isinstance(raw, str) else raw
    except (ValueError, SyntaxError):
        return []
    if isinstance(value, dict):
        value = value.get("images", [])
    return [u for u in value if isinstance(u, str)]


def load_sources(data_dir: Path):
    details = json.loads((data_dir / "hotel-details.json").read_text())
    facts = {h["placeId"]: h for h in json.loads((data_dir / "hotel-facts.json").read_text())}
    raw_path = data_dir / "hotels-data.json"
    scraped = {h["placeId"]: h for h in json.loads(raw_path.read_text())} if raw_path.exists() else {}
    return details, facts, scraped


def build(db_path: Path, data_dir: Path) -> dict:
    details, facts, scraped = load_sources(data_dir)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)

    hotel_rows, amenity_rows = [], set()
    for d in details:
        pid = d["placeId"]
        f = facts.get(pid, {})
        s = scraped.get(pid, {})
        title = f.get("title") or s.get("title") or pid
        price = d.get("price")
        hotel_rows.append((
            pid, title, f.get("city"),
            resolve_region(title, f.get("city"), f.get("region"), s.get("searchString")),
            f.get("categoryName"), f.get("phone"), f.get("website"),
            price, price_band(price), d.get("totalScore"), int(d.get("reviewsCount") or 0),
            d.get("latitude"), d.get("longitude"),
            json.dumps(_parse_images(f.get("imageUrls"))),
        ))
        for raw in (d.get("experience") or {}).get("amenities", []) or []:
            label = canonical_amenity(raw)
            if label:
                amenity_rows.add((pid, label))

    conn.executemany("INSERT INTO hotels VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", hotel_rows)
    conn.executemany("INSERT INTO hotel_amenities VALUES (?,?)", sorted(amenity_rows))

    known = {row[0] for row in hotel_rows}
    review_rows = []
    reviews_csv = data_dir / "raw_reviews.csv"
    if reviews_csv.exists():
        with reviews_csv.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                text = (r.get("comment") or "").strip()
                if text and r.get("hotel_id") in known:
                    rating = float(r["rating"]) if r.get("rating") else None
                    review_rows.append((r["hotel_id"], r.get("date"), rating, text))
    conn.executemany(
        "INSERT INTO reviews (place_id, published_at, rating, text) VALUES (?,?,?,?)", review_rows
    )
    conn.commit()
    conn.close()
    return {"hotels": len(hotel_rows), "amenities": len(amenity_rows), "reviews": len(review_rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "hotels.db")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--skip-aspects", action="store_true", help="Do not score review categories")
    args = parser.parse_args()
    counts = build(args.db, args.data_dir)
    print(f"Built {args.db}: {counts['hotels']} hotels, {counts['amenities']} hotel-amenity pairs, "
          f"{counts['reviews']} reviews")
    if not args.skip_aspects:
        from scripts.extract_aspects import run as score_aspects
        stats = score_aspects(args.db, backend="auto")
        print(f"Review categories: {stats['hotel_categories']} scores for {stats['hotels']} hotels")


if __name__ == "__main__":
    main()
