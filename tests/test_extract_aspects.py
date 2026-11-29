import json
import sqlite3

from scripts.extract_aspects import _snippet, aggregate, mentions_from_llm_cache, run_llm


def test_pyabsa_mentions_are_linked_and_scored(db_path):
    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT place_id, category, pos, neg, score, quote_pos FROM hotel_aspects").fetchall()
    assert rows == [("A", "pool_beach", 1, 0, rows[0][4], "Lovely pool")]
    prior = conn.execute("SELECT pos_share FROM aspect_priors WHERE category='pool_beach'").fetchone()[0]
    assert prior == 1.0
    assert 0.0 < rows[0][4] <= 1.0


def test_smoothing_pulls_small_samples_to_the_average(tmp_path):
    conn = sqlite3.connect(tmp_path / "a.db")
    conn.execute("CREATE TABLE reviews (review_id INTEGER, place_id TEXT, text TEXT)")
    def m(pid, sentiment):
        return {"review_id": 1, "place_id": pid, "category": "food", "term": "food", "sentiment": sentiment,
                "confidence": 0.9, "evidence": "The food was something.", "source": "test"}
    mentions = [m("small", "pos")] + [m("big", "pos")] * 45 + [m("big", "neg")] * 5 + [m("bad", "neg")] * 3
    aggregate(conn, mentions)
    scores = dict(conn.execute("SELECT place_id, score FROM hotel_aspects"))
    assert scores["big"] > scores["small"] > scores["bad"]    # 1 glowing review does not top 45 of 50


def test_snippet_quotes_the_matching_sentence():
    text = "Rooms were dated. The tilapia was amazing! Staff were slow."
    assert _snippet(text, "tilapia") == "The tilapia was amazing!"
    assert _snippet(text, "pool") is None


class _Block:
    type = "tool_use"

    def __init__(self, data):
        self.input = data


class _FakeClient:
    def __init__(self):
        self.messages = self
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        ids = [int(x) for x in __import__("re").findall(r'id="(\d+)"', kwargs["messages"][0]["content"])]
        return type("R", (), {"content": [_Block({"reviews": [
            {"review_id": i, "aspects": [
                {"category": "food", "term": "food", "sentiment": "pos", "evidence": "Great food"},
                {"category": "not-a-category", "term": "x", "sentiment": "pos", "evidence": "x"},
            ]} for i in ids]})]})()


def test_llm_backend_caches_and_resumes(tmp_path):
    reviews = [{"review_id": i, "place_id": "A", "text": f"Review {i}: great food"} for i in range(1, 6)]
    cache = tmp_path / "cache.jsonl"
    client = _FakeClient()
    run_llm(reviews, cache_path=cache, batch_size=2, client=client, model="test")
    assert client.calls == 3
    run_llm(reviews, cache_path=cache, batch_size=2, client=client, model="test")
    assert client.calls == 3                                  # everything cached, nothing re-sent
    mentions = mentions_from_llm_cache(reviews, cache)
    assert len(mentions) == 5 and {m["category"] for m in mentions} == {"food"}   # invalid category dropped
    assert all(json.loads(line)["model"] == "test" for line in cache.read_text().splitlines())
