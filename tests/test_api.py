import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(db_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    from app.main import app
    return TestClient(app)


def test_home_page_asks_the_question(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "What kind of hotel amenities do you want and what&#39;s your budget?" in r.text


def test_sentence_search_renders_results(client):
    r = client.post("/search", data={"text": "a pool and beach in Cape Coast under $100"})
    assert r.status_code == 200
    assert "Hotel A" in r.text and "what I understood" in r.text


def test_empty_sentence_redirects_home(client):
    r = client.post("/search", data={"text": "   "}, follow_redirects=False)
    assert r.status_code == 303


def test_json_api_with_text(client):
    r = client.post("/api/recommend", json={"text": "pool in Cape Coast under $100"})
    body = r.json()
    assert r.status_code == 200
    assert body["query"]["region"] == "Central Region" and body["query"]["max_price"] == 100
    assert body["matches"][0]["place_id"] == "A"
    assert body["matches"][0]["review_score"] > 0


def test_structured_fields_override_the_sentence(client):
    body = client.post("/api/recommend", json={"text": "pool in Cape Coast", "region": "Unknown"}).json()
    assert body["query"]["region"] == "Unknown"
    assert [h["place_id"] for h in body["matches"]] == ["B"] or body["matches"] == []


def test_parse_endpoint(client):
    assert client.get("/api/parse", params={"text": "wifi in Accra"}).json()["amenities"] == ["free wi-fi"]


def test_hotel_detail_shows_review_categories(client):
    r = client.get("/hotels/A")
    assert r.status_code == 200 and "Pool and beach" in r.text
    assert client.get("/api/hotels/nope").status_code == 404


def test_missing_database_returns_503(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "missing.db")
    from app.main import app
    r = TestClient(app).get("/api/options")
    assert r.status_code == 503
    assert "build_db.py" in r.json()["error"]
