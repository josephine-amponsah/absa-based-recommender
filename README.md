# Ghana Hotel Recommender
 
Describe the stay you want in a sentence and get hotels in Ghana ranked by what you asked for and by what past guests actually say about it.
 
> **What kind of hotel amenities do you want and what's your budget?**
> *"A quiet beach resort in Cape Coast with a pool and good food, under $80 a night"*
>
> **Understood:** Central Region · up to $80 a night · pool · beach access · good food and drink · good quiet and safety
>
> **Lemon Beach Resort**, Elmina · $73/night · ★ 4.5
> ✓ pool (pool and beach reviews 85/100) · ✓ beach access · food and drink 90/100
> *"The service, the views and the food was lovely."*
 
Star ratings say little about *why* a hotel is good. Two hotels rated 4.3 can be loved for very different things: one for its food, the other for its quiet rooms. This project reads the reviews with aspect-based sentiment analysis (ABSA), scores every hotel on ten things travellers care about, and uses those scores in the ranking. Each recommendation explains itself with numbers and a quote from a real review.
 
## Skills
 
NLP · aspect-based sentiment analysis · recommender systems · information extraction · web scraping · data cleaning and modelling · API development · LLM structured outputs · offline evaluation
 
## How it works
 
```
 sentence ──► query parser ──► region, price range, amenities, review categories
                                          │
 hotels + amenities (SQLite) ─────────────┤
 review-category scores (ABSA) ───────────┼──► ranking ──► best matches
 ratings and review counts ───────────────┘               similar hotels in other regions
                                                          worth a little more (up to 1.5x budget)
```
 
### 1. Understanding the request
`app/query_parser.py` turns free text into structured preferences:
 
- **Region:** region names and towns (Busua → Western Region, Akosombo → Eastern Region).
- **Budget:** "under $80", "between 40 and 70 dollars", "around 60 a night", amounts in cedis (converted to USD), and words such as *cheap*, *mid-range* and *luxury*.
- **Amenities:** 23 canonical amenities such as pool, beach access, free breakfast and kid-friendly, with negation handled ("no kids").
- **Review categories:** the qualities the traveller cares about, e.g. *quiet*, *good food*, *friendly staff*. Asking for an amenity also implies its category (pool → pool and beach reviews).
The default parser is rule-based (offline, instant). An optional parser uses Claude with a fixed JSON schema, which handles paraphrases better and falls back to the rules on any error.
 
### 2. Reading the reviews (ABSA)
Every aspect a reviewer mentions ("the tilapia was amazing", "rooms were dated") is extracted with its sentiment and assigned to one of ten categories:
 
| Category | Examples of what reviewers mention |
|---|---|
| Rooms | beds, bathroom, shower, AC |
| Cleanliness and upkeep | clean, dirty, maintenance |
| Food and drink | food, breakfast, tilapia, cocktails |
| Service and staff | staff, reception, owner, waiters |
| Location and access | location, road, parking |
| Ambience and scenery | environment, view, garden, music |
| Pool and beach | pool, beach, sea, lagoon |
| Value for money | price, rates, affordable |
| Facilities and Wi-Fi | Wi-Fi, gym, spa, electricity |
| Quiet and safety | security, noise, privacy |
 
Two extraction methods produce the same output (`scripts/extract_aspects.py`):
 
- **PyABSA ATEPC:** a pre-trained BERT aspect-term extraction and polarity model, with the extracted terms mapped to categories by word lists. The default. The model experiments are documented in [ABSA.md](ABSA.md) and the notebooks.
- **LLM structured extraction (optional):** Claude reads each review and returns `{category, term, sentiment, evidence}` from the fixed categories. Reviews in Pidgin or French are handled directly, with no translation step. Results are cached per review, so each one is only sent once.
Each hotel's score for a category is a **smoothed positive share**. A hotel starts at the catalogue average for that category and moves towards its own share as mentions accumulate, so one glowing review cannot outrank 45 positive mentions out of 50. The best positive and negative quote for each category is stored for explanations.
 
### 3. Ranking
```
score = 0.40 × amenities + 0.30 × reviews + 0.20 × rating + 0.10 × popularity      (each 0–1)
```
- **Amenities:** the share of requested amenities a hotel has, weighted by rarity (IDF). Extra amenities never count against a hotel.
- **Reviews:** the average category score over what the traveller cares about, or overall review quality if they named nothing specific.
- **Rating:** a Bayesian-average Google rating, so three 5-star reviews do not beat 300 reviews averaging 4.6.
- **Popularity:** the log of the review count.
Hotels with no listed price are kept and labelled rather than silently filtered out. Results come in three groups (best matches, similar options in other regions, and options slightly above budget), and every card shows a score for each thing the traveller asked for.
 
## Data
 
- **Hotels:** 186 hotels and resorts across six regions (Greater Accra, Central, Western, Eastern, Volta, Ashanti), scraped from Google Maps with Apify in May 2023, with price, rating, coordinates, photos and amenities.
- **Reviews:** 7,365 scraped reviews; 3,454 of them have text and belong to hotels in the catalogue.
- **Aspect mentions:** 5,089 extracted from those reviews with PyABSA, giving category scores for 148 hotels.
- **Cleaning:** amenity spellings are unified ("reastaurant", "kid friendly" and "beach" become restaurant, kid-friendly and beach access), regions are filled from towns and search context, and prices are kept in USD with a separate "unknown" band.
Everything is loaded into SQLite by `scripts/build_db.py`:
 
| Table | Contents |
|---|---|
| `hotels` | one row per hotel: location, price, rating, photos |
| `hotel_amenities` | hotel × canonical amenity |
| `reviews` | written reviews |
| `review_aspects` | one row per extracted aspect mention |
| `hotel_aspects` | per hotel and category: counts, smoothed score, quotes |
| `aspect_priors` | catalogue average per category |
 
## Evaluation
 
`eval/` holds 27 test queries written as traveller sentences, each paired with its intended filters:
 
- `eval/label.py` walks through every hotel that passes a query's filters, so relevant hotels can be marked by hand (not only the model's top picks).
- `eval/evaluate.py` reports NDCG@5, precision@5 and recall@10. It also reports how often the parser recovers the intended region, budget and amenities.
- `--no-reviews` runs the same queries with the review term switched off, which measures how much the ABSA scores add.
Results will be reported here once the relevance labels are complete.
 
## Running it
 
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/build_db.py        # builds data/hotels.db and scores the reviews
uvicorn app.main:app --reload     # http://127.0.0.1:8000
pytest                            # 35 tests
```
 
**Optional LLM features**
 
```bash
export ANTHROPIC_API_KEY=...
python scripts/extract_aspects.py --backend llm --limit 50   # try a sample first
python scripts/extract_aspects.py --backend llm              # all reviews (cached)
QUERY_PARSER=llm uvicorn app.main:app --reload
```
 
**Deployment:** `render.yaml` is a Render Blueprint. Create a new Blueprint from the repo and Render installs the dependencies, builds the database and starts the app, with `/health` as the health check.
 
## API
 
| Endpoint | Purpose |
|---|---|
| `POST /api/recommend` | `{"text": "..."}`, optionally with `region`, `max_price`, `min_price`, `amenities` or `aspects` to override the parser |
| `GET /api/parse?text=...` | how a sentence is understood |
| `GET /api/hotels/{place_id}` | hotel details, category scores and recent reviews |
| `GET /api/options` | regions, amenities and review categories |
 
Interactive documentation is at `/docs`.
 
## Project structure
 
```
app/
  main.py            FastAPI routes: search page, hotel pages, JSON API
  query_parser.py    sentence → region, budget, amenities, review categories
  aspects.py         review categories and the vocabularies that map onto them
  recommender.py     ranking and explanations (pure functions)
  db.py              read-only SQLite access
  vocab.py           canonical amenities, regions and price bands
  schemas.py, config.py
  templates/         chat-style search, result cards, hotel page
scripts/
  build_db.py        scraped JSON/CSV → SQLite, then review scoring
  extract_aspects.py ABSA mentions → category scores (PyABSA or LLM)
eval/                test queries, labelling helper, evaluation
tests/               pytest suite
notebooks/           data collection, cleaning and ABSA experiments
data/                scraped and processed data
```
 
## Tools
 
Python · SQL · FastAPI · SQLite · Jinja and Bootstrap · PyABSA (BERT ATEPC) · Gensim Word2Vec and NLTK (experiments) · Anthropic Claude (optional) · Apify · pytest · Render
 
## Limitations and next steps
 
- **Prices:** prices are as listed on Google Maps in May 2023 and will have changed.
- **Small sample:** PyABSA rarely extracts cleanliness terms, so that category has few mentions. The LLM extraction is expected to cover it better, and comparing the two on hand-labelled sentences is the next experiment.
- **Fixed vocabulary:** the rule parser only understands the words in its lists. Sentence embeddings would let the search match any wording ("somewhere to work remotely by the sea").
- **More to recommend:** day-trip experiences and restaurants alongside hotels.
- **Sponsored listings:** a quality-weighted auction that lets hotels promote their listings without overriding relevance.
 