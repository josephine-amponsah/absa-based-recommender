import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(db_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    from app.main import app
    return TestClient(app)


def test_home_page_lists_regions(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Central Region" in r.text


def test_form_post_renders_results(client):
    r = client.post("/recommendation", data={"region": "", "budget": "", "experience": ["pool", "beach access"]})
    assert r.status_code == 200
    assert "Hotel A" in r.text


def test_json_api_contract(client):
    r = client.post("/api/recommend", json={"region": "Central Region", "budget": "51-70", "experience": ["pool"]})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"query", "matches", "other_regions", "higher_budget"}
    assert body["matches"][0]["place_id"] == "A"
    assert body["matches"][0]["matched"] == ["pool"]


def test_hotel_detail_and_404(client):
    assert client.get("/hotels/A").status_code == 200
    assert client.get("/api/hotels/nope").status_code == 404


def test_missing_database_returns_503(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "missing.db")
    from app.main import app
    r = TestClient(app).get("/api/options")
    assert r.status_code == 503
    assert "build_db.py" in r.json()["error"]
