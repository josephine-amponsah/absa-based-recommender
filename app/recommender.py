"""Content-based hotel ranking (Phase 1 baseline).

Pure functions over a list of hotel dicts, so they can be tested without a database.

Score = W_MATCH * match + W_RATING * rating + W_POPULARITY * popularity, each term in [0, 1]:
  match       share of the requested experiences the hotel offers, weighted by how rare each
              one is (IDF). A hotel is not penalised for offering extra amenities.
  rating      Bayesian-average Google rating, rescaled from 1-5 to 0-1, so a hotel with three
              5-star reviews does not outrank one with 300 reviews averaging 4.6.
  popularity  log of review count, scaled by the catalogue maximum.
"""
from __future__ import annotations

import math
from typing import Optional

from app import config
from app.vocab import UNKNOWN_BAND, next_band


def amenity_idf(hotels: list[dict]) -> dict[str, float]:
    n = len(hotels)
    df: dict[str, int] = {}
    for h in hotels:
        for a in set(h["amenities"]):
            df[a] = df.get(a, 0) + 1
    return {a: math.log((n + 1) / (c + 1)) + 1.0 for a, c in df.items()}


def match_score(amenities: list[str], requested: list[str], idf: dict[str, float]) -> float:
    if not requested:
        return 1.0
    have = set(amenities)
    # Unknown amenities (nobody offers them) get the highest possible weight.
    default = max(idf.values(), default=1.0)
    total = sum(idf.get(r, default) for r in requested)
    got = sum(idf.get(r, default) for r in requested if r in have)
    return got / total if total else 0.0


def catalogue_stats(hotels: list[dict]) -> dict:
    rated = [h for h in hotels if h.get("rating") is not None]
    weight = sum(h["reviews_count"] for h in rated)
    mean = (sum(h["rating"] * h["reviews_count"] for h in rated) / weight) if weight else 4.0
    max_reviews = max((h["reviews_count"] for h in hotels), default=0)
    return {"mean_rating": mean, "max_reviews": max_reviews}


def bayes_rating(rating: Optional[float], reviews: int, mean: float,
                 prior: int = config.BAYES_PRIOR_REVIEWS) -> float:
    r = mean if rating is None else rating
    return (reviews * r + prior * mean) / (reviews + prior)


def score_hotel(hotel: dict, requested: list[str], idf: dict[str, float], stats: dict) -> dict:
    m = match_score(hotel["amenities"], requested, idf)
    br = bayes_rating(hotel.get("rating"), hotel["reviews_count"], stats["mean_rating"])
    rating_term = min(max((br - 1.0) / 4.0, 0.0), 1.0)
    pop = (math.log1p(hotel["reviews_count"]) / math.log1p(stats["max_reviews"])) if stats["max_reviews"] else 0.0
    score = config.W_MATCH * m + config.W_RATING * rating_term + config.W_POPULARITY * pop
    have = set(hotel["amenities"])
    return {
        **hotel,
        "match_score": round(m, 4),
        "bayes_rating": round(br, 3),
        "score": round(score, 4),
        "matched": [r for r in requested if r in have],
        "missing": [r for r in requested if r not in have],
    }


def _reason(h: dict, requested: list[str], note: str = "") -> str:
    parts = []
    if requested:
        parts.append(f"Has {len(h['matched'])} of {len(requested)} requested"
                     + (f": {', '.join(h['matched'])}" if h["matched"] else ""))
    if h.get("rating") is not None:
        parts.append(f"rated {h['rating']:.1f} from {h['reviews_count']} reviews")
    if h["price_band"] == UNKNOWN_BAND:
        parts.append("price not listed")
    if note:
        parts.append(note)
    text = "; ".join(parts)
    return text[:1].upper() + text[1:] if text else ""


def _rank(candidates: list[dict], k: int) -> list[dict]:
    return sorted(candidates, key=lambda h: (-h["score"], -h["reviews_count"], h["title"]))[:k]


def _band_ok(h: dict, budget: Optional[str]) -> bool:
    # Hotels without a listed price are kept (and labelled), not silently dropped.
    return budget is None or h["price_band"] in (budget, UNKNOWN_BAND)


def recommend(hotels: list[dict], region: Optional[str] = None, budget: Optional[str] = None,
              experience: Optional[list[str]] = None,
              k: int = config.TOP_K_MATCHES, k_fallback: int = config.TOP_K_FALLBACK) -> dict:
    requested = list(dict.fromkeys(experience or []))  # de-duplicate, keep order
    idf = amenity_idf(hotels)
    stats = catalogue_stats(hotels)
    scored = [score_hotel(h, requested, idf, stats) for h in hotels]
    relevant = [h for h in scored if not requested or h["match_score"] > 0]

    matches = _rank([h for h in relevant
                     if (region is None or h["region"] == region) and _band_ok(h, budget)], k)
    shown = {h["place_id"] for h in matches}

    other_regions = []
    if region is not None:
        other_regions = _rank([h for h in relevant if h["region"] != region and h["place_id"] not in shown
                               and _band_ok(h, budget)], k_fallback)
        for h in other_regions:
            h["reason"] = _reason(h, requested, f"similar option in {h['region']}")
        shown |= {h["place_id"] for h in other_regions}

    higher_budget = []
    up = next_band(budget) if budget else None
    if up:
        higher_budget = _rank([h for h in relevant if h["price_band"] == up and h["place_id"] not in shown
                               and (region is None or h["region"] == region)], k_fallback)
        for h in higher_budget:
            h["reason"] = _reason(h, requested, f"one band above budget ({up})")

    for h in matches:
        h["reason"] = _reason(h, requested)

    return {"matches": matches, "other_regions": other_regions, "higher_budget": higher_budget}
