import pytest

from app import config
from app.query_parser import parse_llm, parse_rules


@pytest.mark.parametrize("text, region, min_price, max_price, amenities, aspects", [
    ("Somewhere quiet near the beach in Cape Coast with a pool and good food, under $80 a night",
     "Central Region", None, 80, ["pool", "beach access"], ["food", "pool_beach", "noise_safety"]),
    ("cheap place in Accra with wifi and breakfast",
     "Greater Accra", None, config.CHEAP_MAX_PRICE, ["free wi-fi", "free breakfast"], ["food", "value", "facilities"]),
    ("between 40 and 70 dollars, Volta, mountains and nature",
     "Volta Region", 40, 70, ["greens and mountains"], ["ambience"]),
    ("Luxury spa hotel with a gym, no kids please",
     None, config.LUXURY_MIN_PRICE, None, ["gym", "spa"], ["facilities"]),
    ("we are 2 adults and 3 kids for 2-3 nights, pool needed",
     None, None, None, ["pool", "kid-friendly"], ["pool_beach"]),
])
def test_rules_parser(text, region, min_price, max_price, amenities, aspects):
    q = parse_rules(text)
    assert q.region == region
    assert q.min_price == min_price and q.max_price == max_price
    assert q.amenities == amenities
    assert q.aspects == aspects


def test_cedis_are_converted():
    q = parse_rules("in Akosombo, budget 1,100 cedis")
    assert q.region == "Eastern Region"
    assert q.max_price == pytest.approx(1100 / config.CEDIS_PER_USD, rel=1e-3)


def test_spacious_is_not_spa():
    assert "spa" not in parse_rules("a spacious room").amenities


def test_short_city_names_need_capitals():
    assert parse_rules("romantic weekend in Ho").region == "Volta Region"
    assert parse_rules("ho ho, anything nice").region is None


def test_summary_reads_naturally():
    q = parse_rules("pool and good food in Elmina under $70")
    assert q.summary() == ["Central Region", "up to $70 a night", "pool", "good food and drink", "good pool and beach"]


class _FakeBlock:
    type = "tool_use"

    def __init__(self, data):
        self.input = data


class _FakeClient:
    def __init__(self, data):
        self.messages = self
        self._data = data

    def create(self, **kwargs):
        assert kwargs["tool_choice"]["name"] == "set_search"
        return type("R", (), {"content": [_FakeBlock(self._data)]})()


def test_llm_parser_validates_output():
    client = _FakeClient({"region": "Volta Region", "max_price_usd": 60, "min_price_usd": None,
                          "amenities": ["pool", "helipad"], "aspects": ["service", "made-up"]})
    q = parse_llm("anything", client=client)
    assert q.parser == "llm" and q.region == "Volta Region" and q.max_price == 60
    assert q.amenities == ["pool"]                       # unknown amenity dropped
    assert q.aspects == ["service", "pool_beach"]        # unknown aspect dropped, pool implies pool_beach
