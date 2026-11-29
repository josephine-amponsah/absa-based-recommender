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
W_MATCH = 0.60
W_RATING = 0.25
W_POPULARITY = 0.15

# Bayesian average: a hotel needs about this many reviews before its own rating outweighs the catalogue mean.
BAYES_PRIOR_REVIEWS = 20

# How many hotels to return in each result group.
TOP_K_MATCHES = 10
TOP_K_FALLBACK = 5
