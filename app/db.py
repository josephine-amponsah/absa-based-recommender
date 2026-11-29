"""SQLite access. One connection per request, opened through a FastAPI dependency."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterator, Optional

from app import config


class DatabaseMissing(RuntimeError):
    pass


def connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = Path(db_path or config.DB_PATH)
    if not path.exists():
        raise DatabaseMissing(
            f"Database not found at {path}. Build it with: python scripts/build_db.py"
        )
    # Read-only: the web app never writes.
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_conn() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: yields a connection and always closes it."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


_HOTEL_SELECT = """
SELECT h.*, COALESCE(GROUP_CONCAT(a.amenity, '|'), '') AS amenities
FROM hotels h
LEFT JOIN hotel_amenities a ON a.place_id = h.place_id
"""


def _row_to_hotel(row: sqlite3.Row) -> dict:
    hotel = dict(row)
    hotel["amenities"] = sorted(a for a in hotel["amenities"].split("|") if a)
    hotel["image_urls"] = json.loads(hotel["image_urls"] or "[]")
    return hotel


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _attach_aspects(conn: sqlite3.Connection, hotels: list[dict]) -> list[dict]:
    """Add hotel["aspects"] = {category: {pos, neg, neu, mentions, score, quote_pos, quote_neg}}."""
    for h in hotels:
        h["aspects"] = {}
    if not hotels or not _has_table(conn, "hotel_aspects"):
        return hotels
    by_id = {h["place_id"]: h for h in hotels}
    marks = ",".join("?" * len(by_id))
    rows = conn.execute(
        f"SELECT place_id, category, pos, neg, neu, mentions, pos_share, score, quote_pos, quote_neg "
        f"FROM hotel_aspects WHERE place_id IN ({marks})", list(by_id)
    ).fetchall()
    for r in rows:
        entry = dict(r)
        by_id[entry.pop("place_id")]["aspects"][entry.pop("category")] = entry
    return hotels


def fetch_priors(conn: sqlite3.Connection) -> dict[str, float]:
    if not _has_table(conn, "aspect_priors"):
        return {}
    return {r["category"]: r["pos_share"] for r in conn.execute("SELECT category, pos_share FROM aspect_priors")}


def fetch_hotels(conn: sqlite3.Connection) -> list[dict]:
    """The whole catalogue (about 186 hotels), with amenities and review-category scores."""
    rows = conn.execute(_HOTEL_SELECT + " GROUP BY h.place_id").fetchall()
    return _attach_aspects(conn, [_row_to_hotel(r) for r in rows])


def fetch_hotel(conn: sqlite3.Connection, place_id: str) -> Optional[dict]:
    row = conn.execute(_HOTEL_SELECT + " WHERE h.place_id = ? GROUP BY h.place_id", (place_id,)).fetchone()
    return _attach_aspects(conn, [_row_to_hotel(row)])[0] if row else None


def fetch_reviews(conn: sqlite3.Connection, place_id: str, limit: int = 10) -> list[dict]:
    rows = conn.execute(
        "SELECT published_at, rating, text FROM reviews WHERE place_id = ? "
        "ORDER BY published_at DESC LIMIT ?",
        (place_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def fetch_regions(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT region FROM hotels WHERE region != 'Unknown' GROUP BY region ORDER BY region"
    ).fetchall()
    return [r["region"] for r in rows]
