import sqlite3


def test_build_normalises_data(db_path):
    conn = sqlite3.connect(db_path)
    hotels = {r[0]: r for r in conn.execute("SELECT place_id, region, price_band, image_urls FROM hotels")}
    assert hotels["A"][1] == "Central Region"          # derived from city
    assert hotels["A"][2] == "51-70"
    assert hotels["A"][3] == '["https://example.com/a.jpg"]'
    assert hotels["B"][1] == "Unknown"                 # no city, no search string
    assert hotels["B"][2] == "unknown"                 # no price -> its own band
    amenities = {r[0] for r in conn.execute("SELECT amenity FROM hotel_amenities WHERE place_id='A'")}
    assert amenities == {"pool", "beach access", "restaurant"}   # case, alias and typo fixed
    # Empty reviews and reviews for unknown hotels are skipped.
    assert conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 1
