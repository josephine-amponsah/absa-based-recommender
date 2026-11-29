import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def hotels():
    """A tiny hand-made catalogue for unit tests."""
    def h(pid, region, band, price, rating, reviews, amenities, aspects=None):
        return {"place_id": pid, "title": pid, "city": None, "region": region, "price": price,
                "price_band": band, "rating": rating, "reviews_count": reviews,
                "amenities": amenities, "image_urls": [], "aspects": aspects or {}}
    return [
        h("beach_pool", "Central Region", "51-70", 60, 4.5, 200, ["beach access", "pool", "restaurant"]),
        h("pool_only", "Central Region", "51-70", 55, 4.8, 3, ["pool"]),
        h("lots_of_extras", "Central Region", "51-70", 65, 4.4, 150,
          ["beach access", "pool", "restaurant", "gym", "spa", "bar", "free wi-fi", "free parking"]),
        h("no_price", "Central Region", "unknown", None, 4.2, 80, ["beach access", "pool"]),
        h("no_amenities", "Central Region", "51-70", 52, 4.0, 40, []),
        h("volta_beach", "Volta Region", "51-70", 58, 4.6, 120, ["beach access", "pool"]),
        h("pricier", "Central Region", "71-100", 90, 4.7, 300, ["beach access", "pool"]),
    ]


@pytest.fixture
def db_path(tmp_path):
    """A real SQLite file built by scripts/build_db.py from small fixture files."""
    from scripts.build_db import build

    data = tmp_path / "data"
    data.mkdir()
    (data / "hotel-details.json").write_text(json.dumps([
        {"placeId": "A", "reviewsCount": 100, "totalScore": 4.5, "price": 60.0,
         "experience": {"amenities": ["Pool", "Beach", "reastaurant"]}, "latitude": 5.1, "longitude": -1.2},
        {"placeId": "B", "reviewsCount": 10, "totalScore": 4.0, "price": None,
         "experience": {"amenities": []}, "latitude": 6.0, "longitude": 0.5},
    ]))
    (data / "hotel-facts.json").write_text(json.dumps([
        {"placeId": "A", "title": "Hotel A", "city": "Cape Coast", "phone": None,
         "imageUrls": "{'images': ['https://example.com/a.jpg']}", "website": None,
         "categoryName": "Hotel", "region": None},
        {"placeId": "B", "title": "Hotel B", "city": None, "phone": None, "imageUrls": None,
         "website": None, "categoryName": "Resort", "region": None},
    ]))
    (data / "raw_reviews.csv").write_text(
        ",hotel_id,date,rating,comment\n0,A,2023-01-01,5.0,Lovely pool\n1,A,2023-01-02,4.0,\n2,Z,2023-01-03,3.0,Unknown hotel\n"
    )
    (data / "absa-result.json").write_text(json.dumps([
        {"sentence": "Lovely pool", "aspect": ["pool"], "sentiment": ["Positive"], "confidence": [0.99]},
        {"sentence": "Not in the database", "aspect": ["food"], "sentiment": ["Negative"], "confidence": [0.9]},
    ]))
    path = tmp_path / "test.db"
    build(path, data)

    import sqlite3
    from scripts.extract_aspects import aggregate, load_reviews, mentions_from_pyabsa
    conn = sqlite3.connect(path)
    aggregate(conn, mentions_from_pyabsa(load_reviews(conn), data / "absa-result.json"))
    conn.close()
    return path
