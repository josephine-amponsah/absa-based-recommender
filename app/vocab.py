"""Canonical vocabularies shared by the database build, the form and the recommender.

One place defines amenity spellings, price bands and regions, so the form options
always match what is stored in the database.
"""
from __future__ import annotations

import math
from typing import Optional

# --- Amenities -------------------------------------------------------------------

# Raw spelling (lower-cased, stripped) -> canonical label. Anything not listed is kept as is.
AMENITY_ALIASES = {
    "reastaurant": "restaurant",
    "kid friendly": "kid-friendly",
    "good for kids": "kid-friendly",
    "beach": "beach access",
    "green": "greens and mountains",
    "laundry": "laundry service",
}

# Labels shown on the form, grouped as in the original options.json.
# Only amenities that at least a handful of hotels have are offered.
EXPERIENCE_GROUPS = {
    "Scenery": ["beach access", "waterfront", "greens and mountains"],
    "Amenities": [
        "pool", "restaurant", "bar", "gym", "spa", "hot tub",
        "room service", "business center", "golf course",
    ],
    "Perks": [
        "free breakfast", "free wi-fi", "free parking", "kid-friendly",
        "pet-friendly", "accessible", "airport shuttle", "air-conditioned",
        "laundry service", "smoke-free", "kitchen in rooms",
    ],
}


def canonical_amenity(raw: str) -> str:
    label = " ".join(raw.strip().lower().split())
    return AMENITY_ALIASES.get(label, label)


# --- Price bands (price per night, as scraped) --------------------------------------

UNKNOWN_BAND = "unknown"

# (label, lower bound inclusive, upper bound exclusive)
PRICE_BANDS = [
    ("0-30", 0, 31),
    ("31-50", 31, 51),
    ("51-70", 51, 71),
    ("71-100", 71, 101),
    ("101-200", 101, 201),
    ("201-300", 201, 301),
    ("300+", 301, math.inf),
]
BAND_LABELS = [label for label, _, _ in PRICE_BANDS]


def price_band(price: Optional[float]) -> str:
    if price is None or (isinstance(price, float) and math.isnan(price)):
        return UNKNOWN_BAND
    for label, low, high in PRICE_BANDS:
        if low <= price < high:
            return label
    return UNKNOWN_BAND


def next_band(band: str) -> Optional[str]:
    """The band one step more expensive, or None at the top or for unknown."""
    if band not in BAND_LABELS:
        return None
    i = BAND_LABELS.index(band)
    return BAND_LABELS[i + 1] if i + 1 < len(BAND_LABELS) else None


# --- Regions -------------------------------------------------------------------------

# City -> region map, carried over from notebooks/data-manipulation/data-prep.ipynb.
CITY_REGIONS = {
    "Western Region": [
        "Takoradi", "Asanta", "Aboadze", "Busua", "Bogoso", "Esiama", "Akwidaa",
        "Sekondi-Takoradi", "Axim", "Shama",
    ],
    "Eastern Region": [
        "Akosombo", "Awete3so", "Senchi", "Aburi", "New Abirem", "Atimpoku", "Larteh",
        "Akropong", "Nsawam", "Kyebi", "Koforidua", "Peduase", "Nkwatia", "Obo", "Mamfe",
        "Ashyresu", "Anum", "Adukrom", "Pepease", "Peduasi", "Old Tafo", "Kuntanse",
    ],
    "Central Region": [
        "Cape Coast", "Apam", "Elmina", "Gomoa Fetteh", "Brenu", "Sokode Etoe", "Akrade",
        "Adome", "Kpong",
    ],
    "Volta Region": [
        "Sogakope", "Elonyi", "Hohoe", "Abor", "Ho", "Biakpa", "Keta", "Vume", "Akatsi",
        "Dzita", "Betekpo", "Aflao", "Abonse", "Tunu",
    ],
    "Greater Accra": ["Ada", "Accra", "Ada Foah"],
}
_CITY_TO_REGION = {city.lower(): region for region, cities in CITY_REGIONS.items() for city in cities}

# Region named in the Apify search that found the hotel, used when the city is missing.
SEARCH_REGIONS = {
    "hotels and resorts in Cape Coast, Ghana": "Central Region",
    "hotels and resorts in West Region, Ghana": "Western Region",
    "hotels and resorts in Volta Region, Ghana": "Volta Region",
    "hotels and resorts in Accra": "Greater Accra",
}

# Hand fixes where the city and the search disagree with the address.
REGION_OVERRIDES = {
    # Lake Bosomtwe is in the Ashanti Region, although the hotel came up in the Western search.
    "Wildwin Resort": "Ashanti Region",
}

UNKNOWN_REGION = "Unknown"


def resolve_region(title: str, city: Optional[str], region: Optional[str],
                   search_string: Optional[str]) -> str:
    if title in REGION_OVERRIDES:
        return REGION_OVERRIDES[title]
    if region:
        return region
    if city and city.lower() in _CITY_TO_REGION:
        return _CITY_TO_REGION[city.lower()]
    if search_string in SEARCH_REGIONS:
        return SEARCH_REGIONS[search_string]
    return UNKNOWN_REGION
