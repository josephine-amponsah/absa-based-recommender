"""Review categories (the aspect taxonomy) and the word lists that map onto them.

Used in three places:
  * scripts/extract_aspects.py maps PyABSA aspect terms (e.g. "tilapia", "receptionist") to a category.
  * The LLM extraction prompt lists these categories, so the model picks from a fixed set.
  * app/query_parser.py maps words in a traveller's sentence (e.g. "good food", "quiet") to categories.
"""
from __future__ import annotations

import re
from typing import Optional

# Category key -> label shown to users.
CATEGORIES = {
    "rooms": "Rooms",
    "cleanliness": "Cleanliness and upkeep",
    "food": "Food and drink",
    "service": "Service and staff",
    "location": "Location and access",
    "ambience": "Ambience and scenery",
    "pool_beach": "Pool and beach",
    "value": "Value for money",
    "facilities": "Facilities and Wi-Fi",
    "noise_safety": "Quiet and safety",
}
# Generic mentions ("the place", "our stay") count towards a hotel's overall sentiment only.
OVERALL = "overall"

# Aspect term (as extracted from a review) -> category. Multi-word terms are matched first,
# then single words inside the term.
_TERMS = {
    "rooms": """linen kitchenette corridor room rooms bed beds bathroom bathrooms shower showers toilet toilets washroom washrooms
        towels tv apartment accommodation accommodations furniture interior fridge sink comfort ac
        air-conditioning aircon mattress pillow pillows bedroom suite suites sheets""",
    "cleanliness": """clean cleanliness dirty hygiene smell smells dust maintenance renovation upkeep
        mosquitoes insects cockroaches""",
    "food": """pancakes fufu refreshment plates caipirinha vegetarian food foods breakfast meals meal drinks drink dinner lunch menu chef dishes dish pizza
        tilapia buffet cuisine restaurant coffee beer cocktail cocktails seafood lobster bread chicken
        chickens fish snacks taste portions eggs refreshments bar kitchen jollof banku served catering""",
    "service": """waitresses managers service services staff staffs reception owner owners workers management hospitality
        host hosts receptionist manager waiters waiter attendants attendant team personnel hostess
        butler waitress reservations reservation booking wait waiting customer security-guard""",
    "location": """traffic location road roads area access parking surrounding surroundings neighbourhood
        neighborhood directions distance town city transport""",
    "ambience": """sunrise sunset environment atmosphere view views ambience ambiance scenery garden gardens vibe vibes
        music nature setting relaxation breeze landscape greenery plants lake terrace grounds compound
        weather entertainment band serene peaceful serenity calm decor design mountains hills""",
    "pool_beach": """swim pool pools beach beaches swimming poolside sea ocean waves lagoon shore sand river""",
    "value": """price prices rates rate cost costs money value affordable pricing priced expensive cheap
        bill charges""",
    "facilities": """fitness facilities facility wifi wi-fi internet network electricity power amenities gym spa
        conference playground activities events club generator lights lift elevator""",
    "noise_safety": """sleep security noise noisy privacy safe safety quiet loud""",
}
_PHRASES = {
    "swimming pool": "pool_beach", "pool area": "pool_beach", "sea view": "ambience",
    "view of the sea": "ambience", "view of the lake": "ambience", "ocean views": "ambience",
    "sea breeze": "ambience", "live band": "ambience", "roof terrace": "ambience",
    "natural environment": "ambience", "air conditioning": "rooms", "a c": "rooms",
    "hot water": "rooms", "water heater": "rooms", "clean rooms": "cleanliness",
    "room service": "service", "front desk": "service", "customer service": "service",
    "staff members": "service", "car park": "location", "parking space": "location",
    "room rates": "value", "conference room": "facilities", "internet access": "facilities",
    "breakfast buffet": "food", "catering services": "food",
}
_OVERALL_WORDS = set("""place places hotel hotels stay experience spot resort lodge home destination site
    hideout venue guest house business time""".split())

_WORD_TO_CAT = {w: cat for cat, words in _TERMS.items() for w in words.split()}


def category_for_term(term: str) -> Optional[str]:
    """Map an extracted aspect term to a category key, OVERALL, or None if unrelated."""
    t = " ".join(re.sub(r"[^a-z\- ]", " ", term.lower()).split())
    if not t:
        return None
    if t in _PHRASES:
        return _PHRASES[t]
    if t in _WORD_TO_CAT:
        return _WORD_TO_CAT[t]
    for phrase, cat in _PHRASES.items():
        if phrase in t:
            return cat
    words = t.split()
    for w in words:
        if w in _WORD_TO_CAT:
            return _WORD_TO_CAT[w]
    if any(w in _OVERALL_WORDS for w in words):
        return OVERALL
    return None


# Amenities a traveller asks for imply which review categories matter to them.
AMENITY_CATEGORIES = {
    "pool": "pool_beach", "beach access": "pool_beach", "waterfront": "pool_beach",
    "restaurant": "food", "bar": "food", "free breakfast": "food", "room service": "service",
    "free wi-fi": "facilities", "gym": "facilities", "spa": "facilities", "business center": "facilities",
    "greens and mountains": "ambience", "air-conditioned": "rooms", "kitchen in rooms": "rooms",
}

# Words in a traveller's sentence that signal they care about a category (regex fragments).
QUERY_CUES = {
    "rooms": r"comfortable|comfy|spacious|big rooms?|nice rooms?|good beds?|room quality",
    "cleanliness": r"clean|hygien|well[- ]kept|tidy",
    "food": r"good food|great food|nice food|delicious|tasty|local food|food|cuisine|meals?|eat",
    "service": r"friendly|good service|great service|helpful|hospitab|welcoming|staff",
    "location": r"central location|centrally|close to (town|the city|the centre|the center|everything|the airport)|easy to (get|find|reach)|good location|location",
    "ambience": r"relax|serene|peaceful|calm|scenic|view|nature|romantic|ambien|vibe|atmosphere|chill",
    "pool_beach": r"swim|ocean|sea\b|beach|pool",
    "value": r"value for money|good value|worth|affordable|good price|cheap|inexpensive",
    "facilities": r"wi-?fi|internet|work(ing)? remote|facilit|amenit",
    "noise_safety": r"quiet|safe|secure|security|privacy|private|no noise",
}
