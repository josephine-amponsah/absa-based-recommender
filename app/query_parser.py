"""Turn a traveller's sentence into structured search preferences.

    "Somewhere quiet near the beach in Cape Coast with a pool and good food, under $80 a night"
      -> region=Central Region, max_price=80, amenities=[beach access, pool],
         aspects=[noise_safety, pool_beach, food]

Two parsers with the same output:
  rules  Regular expressions and word lists. Offline, instant, the default.
  llm    Claude with a fixed JSON schema. Handles paraphrases and Pidgin better. Used when
         QUERY_PARSER=llm and ANTHROPIC_API_KEY are set; falls back to rules on any error.
"""
from __future__ import annotations

import os
import re
from typing import Optional

from pydantic import BaseModel, Field

from app import config
from app.aspects import AMENITY_CATEGORIES, CATEGORIES, QUERY_CUES
from app.vocab import CITY_REGIONS, EXPERIENCE_GROUPS


class ParsedQuery(BaseModel):
    text: str = ""
    region: Optional[str] = None
    max_price: Optional[float] = Field(None, description="Upper bound per night, in listing currency (USD)")
    min_price: Optional[float] = None
    amenities: list[str] = Field(default_factory=list)
    aspects: list[str] = Field(default_factory=list, description="Review categories the traveller cares about")
    parser: str = "rules"

    def summary(self) -> list[str]:
        """Short human-readable pieces for the 'here is what I understood' message."""
        parts = []
        if self.region:
            parts.append(self.region)
        if self.min_price and self.max_price:
            parts.append(f"${self.min_price:.0f}–${self.max_price:.0f} a night")
        elif self.max_price:
            parts.append(f"up to ${self.max_price:.0f} a night")
        elif self.min_price:
            parts.append(f"from ${self.min_price:.0f} a night")
        parts += self.amenities
        # Categories implied by an amenity (pool -> pool and beach) are not repeated.
        implied = {AMENITY_CATEGORIES.get(a) for a in self.amenities}
        parts += [f"good {CATEGORIES[a].lower()}" for a in self.aspects if a in CATEGORIES and a not in implied]
        return parts


ALL_AMENITIES = [a for group in EXPERIENCE_GROUPS.values() for a in group]

# --- word lists -----------------------------------------------------------------------

_REGION_PATTERNS = {
    "Greater Accra": r"greater accra|accra|tema|labadi|osu|east legon|airport residential|kokrobite|ada foah|ada",
    "Central Region": r"central region|cape coast|elmina|anomabo|winneba|kakum|brenu|apam",
    "Western Region": r"western region|west region|western|takoradi|sekondi|busua|axim|ankobra|cape three points|shama",
    "Volta Region": r"volta region|volta|keta|sogakope|hohoe|aflao|wli|amedzofe|tunu",
    "Eastern Region": r"eastern region|eastern|akosombo|aburi|koforidua|senchi|atimpoku|kyebi",
    "Ashanti Region": r"ashanti|kumasi|bosomtwe|lake bosomtwi?e",
}

_AMENITY_PATTERNS = {
    "pool": r"pool|swim(ming)?",
    "beach access": r"beach|seaside|by the sea|sea ?front|ocean ?front|on the coast",
    "waterfront": r"waterfront|lake ?side|riverside|by the (lake|river|lagoon)|lagoon|river ?view",
    "greens and mountains": r"mountains?|hills?|greenery|forest|countryside|nature|rainforest",
    "free wi-fi": r"wi-?fi|internet",
    "free breakfast": r"breakfast",
    "free parking": r"parking|park (my|the|our) car",
    "kid-friendly": r"kids?|children|child|family|families|toddlers?",
    "pet-friendly": r"pets?|dogs?|cats?",
    "gym": r"gym|fitness|work ?out",
    "spa": r"spa|massages?",
    "restaurant": r"restaurant|dine|dining",
    "bar": r"\bbar\b|cocktails?|drinks",
    "hot tub": r"hot ?tub|jacuzzi",
    "golf course": r"golf",
    "airport shuttle": r"airport (shuttle|pick ?-?up|transfer|drop)",
    "air-conditioned": r"air ?-?con(ditioning|ditioned)?|\ba/?c\b",
    "accessible": r"wheelchair|accessib\w*|disabilit\w*|disabled",
    "room service": r"room service",
    "business center": r"business (center|centre)|conference|meeting room|co-?working",
    "laundry service": r"laundry|washing",
    "kitchen in rooms": r"kitchen|self[- ]catering|cook (my|our) own",
    "smoke-free": r"non[- ]?smoking|smoke[- ]free",
}

_NEGATION = r"(?:no|not|without|don'?t (?:need|want|care about)|never mind|except)\s+(?:\w+\s+){0,2}$"

_CURRENCY = r"(?:\$|usd|us dollars?|dollars?|ghs|gh₵|₵|cedis?|ghc)"
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)\s*(k\b)?"
_CEDI = re.compile(r"ghs|gh₵|₵|cedi|ghc")


def _amount(num: str, k: Optional[str], context: str) -> float:
    value = float(num.replace(",", "")) * (1000 if k else 1)
    if _CEDI.search(context):
        value = value / config.CEDIS_PER_USD
    return round(value, 2)


def _parse_budget(t: str) -> tuple[Optional[float], Optional[float]]:
    # between 40 and 80 / 40-80 dollars / from $40 to $80
    m = re.search(rf"(?:between|from)?\s*{_CURRENCY}?\s*{_NUMBER}\s*{_CURRENCY}?\s*(?:-|–|to|and)\s*{_CURRENCY}?\s*{_NUMBER}\s*{_CURRENCY}?", t)
    if m:
        low, high = _amount(m.group(1), m.group(2), m.group(0)), _amount(m.group(3), m.group(4), m.group(0))
        has_currency = re.search(_CURRENCY, m.group(0))
        priced = re.search(r"budget|per night|a night|price|between|spend", t) and min(low, high) >= 10
        if has_currency or priced:
            return (min(low, high), max(low, high))
    # under $80 / max 80 cedis / budget of 80 / around 60
    m = re.search(rf"(under|below|less than|max(?:imum)?|up to|at most|no more than|not more than|within|"
                  rf"budget(?: is| of)?|around|about|roughly|approximately|~)\s*(?:of\s*)?{_CURRENCY}?\s*{_NUMBER}\s*{_CURRENCY}?", t)
    if m:
        value = _amount(m.group(2), m.group(3), m.group(0))
        if m.group(1) in ("around", "about", "roughly", "approximately", "~"):
            return (None, round(value * 1.15, 2))
        return (None, value)
    # $80 / 80 dollars / 80 a night
    m = re.search(rf"{_CURRENCY}\s*{_NUMBER}|{_NUMBER}\s*(?:{_CURRENCY}|(?:a|per|/)\s*night)", t)
    if m:
        num, k = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        return (None, _amount(num, k, m.group(0)))
    if re.search(r"luxury|luxurious|upscale|high[- ]end|five[- ]star|5[- ]star|splurge", t):
        return (config.LUXURY_MIN_PRICE, None)
    if re.search(r"mid[- ]?range|moderate|not too expensive", t):
        return (None, config.MIDRANGE_MAX_PRICE)
    if re.search(r"cheap|budget|affordable|low[- ]cost|inexpensive|backpack", t):
        return (None, config.CHEAP_MAX_PRICE)
    return (None, None)


def _parse_region(text: str) -> Optional[str]:
    t = text.lower()
    for region, pattern in _REGION_PATTERNS.items():
        if re.search(rf"\b(?:{pattern})\b", t):
            return region
    for region, cities in CITY_REGIONS.items():
        for city in cities:
            # Short names such as "Ho" must be capitalised to avoid matching ordinary words.
            flags = 0 if len(city) <= 3 else re.IGNORECASE
            if re.search(rf"\b{re.escape(city)}\b", text, flags):
                return region
    return None


def _negated(t: str, start: int) -> bool:
    return re.search(_NEGATION, t[max(0, start - 30):start]) is not None


def _parse_amenities(t: str) -> list[str]:
    found = []
    for amenity, pattern in _AMENITY_PATTERNS.items():
        for m in re.finditer(rf"\b(?:{pattern})\b", t):
            if not _negated(t, m.start()):
                found.append(amenity)
                break
    return found


def _parse_aspects(t: str, amenities: list[str]) -> list[str]:
    found = []
    for cat, pattern in QUERY_CUES.items():
        m = re.search(rf"\b(?:{pattern})", t)
        if m and not _negated(t, m.start()):
            found.append(cat)
    for a in amenities:  # asking for a pool means pool reviews matter too
        cat = AMENITY_CATEGORIES.get(a)
        if cat and cat not in found:
            found.append(cat)
    # A price-only word such as "cheap" signals value for money, not a separate category.
    return [c for c in CATEGORIES if c in found]


def parse_rules(text: str) -> ParsedQuery:
    t = " ".join(text.lower().split())
    min_price, max_price = _parse_budget(t)
    amenities = _parse_amenities(t)
    return ParsedQuery(text=text, region=_parse_region(text), min_price=min_price, max_price=max_price,
                       amenities=amenities, aspects=_parse_aspects(t, amenities), parser="rules")


# --- optional LLM parser ----------------------------------------------------------------

_LLM_TOOL = {
    "name": "set_search",
    "description": "Structured hotel search preferences extracted from the traveller's message.",
    "input_schema": {
        "type": "object",
        "properties": {
            "region": {"type": ["string", "null"], "enum": [*_REGION_PATTERNS, None]},
            "max_price_usd": {"type": ["number", "null"], "description": "Upper budget per night in USD"},
            "min_price_usd": {"type": ["number", "null"]},
            "amenities": {"type": "array", "items": {"type": "string", "enum": ALL_AMENITIES}},
            "aspects": {"type": "array", "items": {"type": "string", "enum": list(CATEGORIES)},
                        "description": "Qualities the traveller cares about: " +
                                       "; ".join(f"{k} = {v}" for k, v in CATEGORIES.items())},
        },
        "required": ["region", "max_price_usd", "min_price_usd", "amenities", "aspects"],
    },
}


def parse_llm(text: str, client=None) -> ParsedQuery:
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    response = client.messages.create(
        model=os.getenv("QUERY_MODEL", "claude-haiku-5-5"), max_tokens=512,
        system=("You convert a traveller's request for a hotel in Ghana into search filters. Only set what "
                "the message states or clearly implies. Convert cedis to USD at "
                f"{config.CEDIS_PER_USD} GHS per USD. Always call set_search."),
        tools=[_LLM_TOOL], tool_choice={"type": "tool", "name": "set_search"},
        messages=[{"role": "user", "content": text}],
    )
    data = next(b.input for b in response.content if getattr(b, "type", "") == "tool_use")
    amenities = [a for a in data.get("amenities", []) if a in ALL_AMENITIES]
    aspects = [a for a in data.get("aspects", []) if a in CATEGORIES]
    for a in amenities:
        cat = AMENITY_CATEGORIES.get(a)
        if cat and cat not in aspects:
            aspects.append(cat)
    return ParsedQuery(text=text, region=data.get("region"), max_price=data.get("max_price_usd"),
                       min_price=data.get("min_price_usd"), amenities=amenities,
                       aspects=[c for c in CATEGORIES if c in aspects], parser="llm")


def parse(text: str) -> ParsedQuery:
    if os.getenv("QUERY_PARSER", "rules") == "llm" and os.getenv("ANTHROPIC_API_KEY"):
        try:
            return parse_llm(text)
        except Exception:
            pass  # never let the parser take the app down; rules always work
    return parse_rules(text)
