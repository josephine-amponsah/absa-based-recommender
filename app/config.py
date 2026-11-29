"""App settings. Every path is built from this file's location, so the app runs from any working directory."""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
DATA_DIR = ROOT_DIR / "data"
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

# SQLite file built by scripts/build_db.py. Override with the DB_PATH environment variable.
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "hotels.db"))

# Ranking weights (must sum to 1). Tune these against eval/queries.json.
W_MATCH = 0.40      # share of requested amenities the hotel has
W_REVIEWS = 0.30    # review-category scores for what the traveller cares about
W_RATING = 0.20     # Bayesian-average star rating
W_POPULARITY = 0.10 # number of reviews

# Budget words in a sentence ("cheap", "mid-range", "luxury"), in USD per night.
CHEAP_MAX_PRICE = 50
MIDRANGE_MAX_PRICE = 100
LUXURY_MIN_PRICE = 150
# Used to convert budgets typed in cedis. Update to the current rate.
CEDIS_PER_USD = float(os.getenv("CEDIS_PER_USD", "11.0"))
# "Worth a little more" shows hotels up to this multiple of the stated maximum price.
STRETCH_FACTOR = 1.5

# Bayesian average: a hotel needs about this many reviews before its own rating outweighs the catalogue mean.
BAYES_PRIOR_REVIEWS = 20

# How many hotels to return in each result group.
TOP_K_MATCHES = 10
TOP_K_FALLBACK = 5
