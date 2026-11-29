"""Hotel ranking: amenities + review categories + rating + popularity (Phase 2).

Pure functions over a list of hotel dicts, so they can be tested without a database.

score = W_MATCH * amenities + W_REVIEWS * reviews + W_RATING * rating + W_POPULARITY * popularity
  amenities   share of the requested amenities the hotel has, weighted by rarity (IDF).
              Extra amenities never count against a hotel. 1.0 when none were requested.
  reviews     average review-category score over the categories the traveller cares about
              (from their words and the amenities they asked for). If they named none, the
              hotel's overall review quality across all categories. Each category score is a
              smoothed positive share, starting at the catalogue average for hotels with few mentions.
  rating      Bayesian-average Google rating, rescaled from 1-5 to 0-1.
  popularity  log of review count, scaled by the catalogue maximum.
"""
from __future__ import annotations

import math
from typing import Optional

from app import config
from app.aspects import AMENITY_CATEGORIES, CATEGORIES, OVERALL

DEFAULT_PRIOR = 0.8


# --- components -----------------------------------------------------------------------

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
    default = max(idf.values(), default=1.0)  # an amenity nobody offers weighs the most
    total = sum(idf.get(r, default) for r in requested)
    got = sum(idf.get(r, default) for r in requested if r in have)
    return got / total if total else 0.0


def category_score(hotel: dict, category: str, priors: dict[str, float]) -> float:
    entry = hotel.get("aspects", {}).get(category)
    return entry["score"] if entry else priors.get(category, DEFAULT_PRIOR)


def review_score(hotel: dict, wanted: list[str], priors: dict[str, float]) -> float:
    if wanted:
        return sum(category_score(hotel, c, priors) for c in wanted) / len(wanted)
    # Nothing specific asked for: overall quality, weighting categories by how often they are mentioned.
    entries = [e for c, e in hotel.get("aspects", {}).items() if c in CATEGORIES or c == OVERALL]
    total = sum(e["mentions"] for e in entries)
    if not total:
        return priors.get(OVERALL, DEFAULT_PRIOR)
    return sum(e["score"] * e["mentions"] for e in entries) / total


def catalogue_stats(hotels: list[dict]) -> dict:
    rated = [h for h in hotels if h.get("rating") is not None]
    weight = sum(h["reviews_count"] for h in rated)
    mean = (sum(h["rating"] * h["reviews_count"] for h in rated) / weight) if weight else 4.0
    return {"mean_rating": mean, "max_reviews": max((h["reviews_count"] for h in hotels), default=0)}


def bayes_rating(rating: Optional[float], reviews: int, mean: float,
                 prior: int = config.BAYES_PRIOR_REVIEWS) -> float:
    r = mean if rating is None else rating
    return (reviews * r + prior * mean) / (reviews + prior)


# --- explanations ------------------------------------------------------------------------

def _highlights(hotel: dict, wanted: list[str]) -> tuple[list[dict], list[dict]]:
    """Praised and criticised categories worth telling the traveller about."""
    praised, warned = [], []
    order = wanted + [c for c in CATEGORIES if c not in wanted]
    for c in order:
        e = hotel.get("aspects", {}).get(c)
        if not e or e["pos"] + e["neg"] < 2:
            continue
        item = {"category": c, "label": CATEGORIES[c], "mentions": e["pos"] + e["neg"],
                "pos_share": e["pos"] / (e["pos"] + e["neg"]), "score": e["score"],
                "quote": None, "wanted": c in wanted}
        if item["pos_share"] >= 0.8:
            praised.append({**item, "quote": e.get("quote_pos")})
        elif item["pos_share"] < 0.6 and c in wanted:
            warned.append({**item, "quote": e.get("quote_neg")})
    praised.sort(key=lambda i: (not i["wanted"], -i["score"]))
    return praised[:3], warned[:2]


def _breakdown(hotel: dict, amenities: list[str], wanted: list[str], priors: dict) -> list[dict]:
    """One row per thing the traveller asked for, for the result card.

    Amenity rows say whether the hotel has it and, where reviews cover it, how guests rate it
    (e.g. pool -> the pool and beach category). Remaining categories (e.g. quiet) get their own rows.
    Scores are 0-100. `estimated` means too few mentions, so the score is mostly the catalogue average.
    """
    def review(cat):
        e = hotel.get("aspects", {}).get(cat)
        mentions = (e["pos"] + e["neg"]) if e else 0
        score = category_score(hotel, cat, priors)
        return {"category": cat, "category_label": CATEGORIES[cat], "score": round(score * 100),
                "mentions": mentions, "estimated": mentions < 3}

    rows, covered = [], set()
    have = set(hotel["amenities"])
    for a in amenities:
        cat = AMENITY_CATEGORIES.get(a)
        row = {"label": a, "kind": "amenity", "has": a in have, **({"review": review(cat)} if cat else {})}
        rows.append(row)
        if cat:
            covered.add(cat)
    for cat in wanted:
        if cat not in covered:
            rows.append({"label": CATEGORIES[cat], "kind": "category", "has": None, "review": review(cat)})
    return rows


def _reason(h: dict, amenities: list[str], note: str = "") -> str:
    parts = []
    if amenities:
        parts.append(f"Has {len(h['matched'])} of {len(amenities)} requested"
                     + (f" ({', '.join(h['matched'])})" if h["matched"] else ""))
    if h["praised"]:
        p = h["praised"][0]
        parts.append(f"guests praise the {p['label'].lower()} ({p['mentions']} mentions, {p['pos_share']:.0%} positive)")
    for w in h["warned"]:
        parts.append(f"mixed reviews on {w['label'].lower()} ({w['pos_share']:.0%} positive)")
    if h.get("rating") is not None:
        parts.append(f"rated {h['rating']:.1f} from {h['reviews_count']} reviews")
    if h.get("price") is None:
        parts.append("price not listed")
    if note:
        parts.append(note)
    text = "; ".join(parts)
    return text[:1].upper() + text[1:] if text else ""


# --- ranking ----------------------------------------------------------------------------

def score_hotel(hotel: dict, amenities: list[str], wanted: list[str], idf: dict, stats: dict,
                priors: dict) -> dict:
    m = match_score(hotel["amenities"], amenities, idf)
    rv = review_score(hotel, wanted, priors)
    br = bayes_rating(hotel.get("rating"), hotel["reviews_count"], stats["mean_rating"])
    rating_term = min(max((br - 1.0) / 4.0, 0.0), 1.0)
    pop = math.log1p(hotel["reviews_count"]) / math.log1p(stats["max_reviews"]) if stats["max_reviews"] else 0.0
    score = (config.W_MATCH * m + config.W_REVIEWS * rv + config.W_RATING * rating_term
             + config.W_POPULARITY * pop)
    have = set(hotel["amenities"])
    praised, warned = _highlights(hotel, wanted)
    return {
        **hotel,
        "match_score": round(m, 4), "review_score": round(rv, 4), "bayes_rating": round(br, 3),
        "score": round(score, 4),
        "matched": [a for a in amenities if a in have], "missing": [a for a in amenities if a not in have],
        "praised": praised, "warned": warned,
        "breakdown": _breakdown(hotel, amenities, wanted, priors),
    }


def _rank(candidates: list[dict], k: int) -> list[dict]:
    return sorted(candidates, key=lambda h: (-h["score"], -h["reviews_count"], h["title"]))[:k]


def _in_budget(h: dict, min_price: Optional[float], max_price: Optional[float]) -> bool:
    # Hotels without a listed price are kept (and labelled), not silently dropped.
    if h.get("price") is None:
        return True
    return (min_price is None or h["price"] >= min_price) and (max_price is None or h["price"] <= max_price)


def recommend(hotels: list[dict], region: Optional[str] = None, max_price: Optional[float] = None,
              min_price: Optional[float] = None, amenities: Optional[list[str]] = None,
              aspects: Optional[list[str]] = None, priors: Optional[dict[str, float]] = None,
              k: int = config.TOP_K_MATCHES, k_fallback: int = config.TOP_K_FALLBACK) -> dict:
    amenities = list(dict.fromkeys(amenities or []))
    wanted = [c for c in dict.fromkeys(aspects or []) if c in CATEGORIES]
    priors = priors or {}
    idf = amenity_idf(hotels)
    stats = catalogue_stats(hotels)
    scored = [score_hotel(h, amenities, wanted, idf, stats, priors) for h in hotels]
    relevant = [h for h in scored if not amenities or h["match_score"] > 0]

    matches = _rank([h for h in relevant if (region is None or h["region"] == region)
                     and _in_budget(h, min_price, max_price)], k)
    for h in matches:
        h["reason"] = _reason(h, amenities)
    shown = {h["place_id"] for h in matches}

    other_regions = []
    if region is not None:
        other_regions = _rank([h for h in relevant if h["region"] != region and h["place_id"] not in shown
                               and _in_budget(h, min_price, max_price)], k_fallback)
        for h in other_regions:
            h["reason"] = _reason(h, amenities, f"similar option in {h['region']}")
        shown |= {h["place_id"] for h in other_regions}

    higher_budget = []
    if max_price is not None:
        ceiling = max_price * config.STRETCH_FACTOR
        higher_budget = _rank([h for h in relevant if h["place_id"] not in shown and h.get("price") is not None
                               and max_price < h["price"] <= ceiling
                               and (region is None or h["region"] == region)], k_fallback)
        for h in higher_budget:
            h["reason"] = _reason(h, amenities, f"${h['price']:.0f} a night, above your ${max_price:.0f}")

    return {"matches": matches, "other_regions": other_regions, "higher_budget": higher_budget}
