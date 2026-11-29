from app.recommender import bayes_rating, match_score, recommend, review_score
from app.vocab import canonical_amenity, next_band, price_band


def ids(group):
    return [h["place_id"] for h in group]


def aspect(pos, neg, score, quote=None):
    return {"pos": pos, "neg": neg, "neu": 0, "mentions": pos + neg, "pos_share": pos / (pos + neg),
            "score": score, "quote_pos": quote, "quote_neg": None}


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


def test_price_filter_keeps_unknown_prices(hotels):
    res = recommend(hotels, region="Central Region", max_price=70, amenities=["beach access", "pool"])
    got = ids(res["matches"])
    assert "volta_beach" not in got and "pricier" not in got
    assert "no_price" in got
    assert "no_amenities" not in got
    assert "price not listed" in next(h for h in res["matches"] if h["place_id"] == "no_price")["reason"]


def test_well_reviewed_full_match_beats_tiny_sample(hotels):
    got = ids(recommend(hotels, region="Central Region", max_price=70, amenities=["pool"])["matches"])
    assert got.index("beach_pool") < got.index("pool_only")


def test_review_categories_change_the_order(hotels):
    for h in hotels:
        if h["place_id"] == "beach_pool":
            h["aspects"] = {"food": aspect(1, 9, 0.30)}
        if h["place_id"] == "lots_of_extras":
            h["aspects"] = {"food": aspect(20, 1, 0.93, "The jollof was superb.")}
    without = ids(recommend(hotels, region="Central Region", amenities=["beach access"])["matches"])
    with_food = recommend(hotels, region="Central Region", amenities=["beach access"], aspects=["food"])
    got = ids(with_food["matches"])
    assert got.index("lots_of_extras") < got.index("beach_pool")

    top = next(h for h in with_food["matches"] if h["place_id"] == "lots_of_extras")
    assert top["praised"][0]["category"] == "food" and "praise the food" in top["reason"]
    weak = next(h for h in with_food["matches"] if h["place_id"] == "beach_pool")
    assert weak["warned"] and "mixed reviews on food" in weak["reason"]


def test_hotels_without_mentions_get_the_category_average():
    hotel = {"aspects": {}}
    assert review_score(hotel, ["food"], {"food": 0.85}) == 0.85


def test_fallback_groups(hotels):
    res = recommend(hotels, region="Central Region", max_price=70, amenities=["beach access"])
    assert ids(res["other_regions"]) == ["volta_beach"]
    assert ids(res["higher_budget"]) == ["pricier"]          # $90 is within 1.5 x $70
    all_ids = ids(res["matches"]) + ids(res["other_regions"]) + ids(res["higher_budget"])
    assert len(all_ids) == len(set(all_ids))


def test_no_preferences_returns_ranked_catalogue(hotels):
    res = recommend(hotels)
    assert len(res["matches"]) == len(hotels)
    scores = [h["score"] for h in res["matches"]]
    assert scores == sorted(scores, reverse=True)


def test_hotels_without_amenities_do_not_crash(hotels):
    res = recommend([h for h in hotels if h["place_id"] == "no_amenities"], amenities=["pool"])
    assert res["matches"] == []


def test_vocab_helpers():
    assert canonical_amenity("  Reastaurant ") == "restaurant"
    assert price_band(None) == "unknown"
    assert price_band(30.5) == "0-30" and price_band(31) == "31-50" and price_band(800) == "300+"
    assert next_band("300+") is None and next_band("51-70") == "71-100"


def test_card_breakdown_scores_what_was_asked(hotels):
    for h in hotels:
        if h["place_id"] == "beach_pool":
            h["aspects"] = {"pool_beach": aspect(9, 1, 0.88), "noise_safety": aspect(1, 0, 0.81)}
    res = recommend(hotels, region="Central Region", amenities=["pool", "gym"], aspects=["noise_safety"],
                    priors={"pool_beach": 0.8, "noise_safety": 0.75, "facilities": 0.6})
    card = next(h for h in res["matches"] if h["place_id"] == "beach_pool")
    rows = {r["label"]: r for r in card["breakdown"]}
    assert list(rows) == ["pool", "gym", "Quiet and safety"]
    assert rows["pool"]["has"] is True and rows["pool"]["review"]["score"] == 88
    assert rows["pool"]["review"]["estimated"] is False
    assert rows["gym"]["has"] is False and rows["gym"]["review"]["score"] == 60     # facilities average
    assert rows["Quiet and safety"]["review"]["estimated"] is True                 # only 1 mention
