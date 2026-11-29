from app.recommender import bayes_rating, match_score, recommend
from app.vocab import canonical_amenity, next_band, price_band


def ids(group):
    return [h["place_id"] for h in group]


def test_extra_amenities_do_not_lower_the_match():
    idf = {"pool": 1.0, "beach access": 1.0, "gym": 2.0}
    lean = match_score(["pool", "beach access"], ["pool", "beach access"], idf)
    rich = match_score(["pool", "beach access", "gym", "spa", "bar"], ["pool", "beach access"], idf)
    assert lean == rich == 1.0


def test_rare_amenities_weigh_more():
    idf = {"pool": 1.0, "golf course": 3.0}
    assert match_score(["golf course"], ["pool", "golf course"], idf) > match_score(["pool"], ["pool", "golf course"], idf)


def test_bayes_rating_shrinks_small_samples():
    assert bayes_rating(5.0, 3, mean=4.2) < bayes_rating(4.6, 300, mean=4.2)


def test_matches_respect_filters_and_keep_unknown_prices(hotels):
    res = recommend(hotels, region="Central Region", budget="51-70", experience=["beach access", "pool"])
    got = ids(res["matches"])
    assert "volta_beach" not in got and "pricier" not in got
    assert "no_price" in got                   # unknown price is shown, not dropped
    assert "no_amenities" not in got           # offers nothing requested
    no_price = next(h for h in res["matches"] if h["place_id"] == "no_price")
    assert "price not listed" in no_price["reason"]


def test_well_reviewed_full_match_beats_tiny_sample(hotels):
    res = recommend(hotels, region="Central Region", budget="51-70", experience=["pool"])
    got = ids(res["matches"])
    assert got.index("beach_pool") < got.index("pool_only")


def test_fallback_groups(hotels):
    res = recommend(hotels, region="Central Region", budget="51-70", experience=["beach access"])
    assert ids(res["other_regions"]) == ["volta_beach"]
    assert ids(res["higher_budget"]) == ["pricier"]
    all_ids = ids(res["matches"]) + ids(res["other_regions"]) + ids(res["higher_budget"])
    assert len(all_ids) == len(set(all_ids))   # no hotel appears twice


def test_no_preferences_returns_ranked_catalogue(hotels):
    res = recommend(hotels)
    assert len(res["matches"]) == len(hotels)
    scores = [h["score"] for h in res["matches"]]
    assert scores == sorted(scores, reverse=True)


def test_hotels_without_amenities_do_not_crash(hotels):
    res = recommend([h for h in hotels if h["place_id"] == "no_amenities"], experience=["pool"])
    assert res["matches"] == []


def test_vocab_helpers():
    assert canonical_amenity("  Reastaurant ") == "restaurant"
    assert price_band(None) == "unknown"
    assert price_band(30.5) == "0-30" and price_band(31) == "31-50" and price_band(800) == "300+"
    assert next_band("300+") is None and next_band("51-70") == "71-100"
