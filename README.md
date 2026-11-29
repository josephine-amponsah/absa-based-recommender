# Destination Recommender (Content-based)

The Destination Recommender Application is a project aimed at providing personalized destination recommendations to users based on their preferences and interests. The goal is to enhance the travel planning experience by leveraging machine learning models and creating a user-friendly web application.

## Skills

- NLP
- Recommender systems
- Clustering
- Web scraping
- Data Cleaning
- API development
- Data modelling

# Table of Contents

1. Code Structure
2. Tools & Packages
3. Data
4. ML Model Training
5. Results
6. API Development
7. Web Application Development
8. Future Development

# 1. Code Structure

```
app/
  main.py          FastAPI routes: chat-style search page, hotel pages and the JSON API
  query_parser.py  turns a sentence into region, budget, amenities and review categories
  aspects.py       the review categories and the word lists that map onto them
  recommender.py   ranking logic (pure functions, unit-tested)
  db.py            SQLite access, one read-only connection per request
  vocab.py         canonical amenities, price bands and regions
  schemas.py       request and response models
  config.py        paths and ranking weights
  templates/       Jinja pages (search, results, hotel detail)
scripts/build_db.py         builds data/hotels.db from the scraped JSON and CSV files, then scores reviews
scripts/extract_aspects.py  review-category scores from PyABSA output or an LLM (cached)
eval/                hand-labelled queries, labelling helper and NDCG evaluation
tests/               pytest suite
notebooks/           data collection, cleaning and ABSA experiments
data/                scraped and processed data
```

## Running locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/build_db.py          # creates data/hotels.db (SQLite) and scores review categories
uvicorn app.main:app --reload       # open http://127.0.0.1:8000
pytest                              # run the tests
```

The home page asks *"What kind of hotel amenities do you want and what's your budget?"* and takes a
sentence such as "a quiet beach resort in Cape Coast with a pool and good food, under $80 a night".

JSON API: `POST /api/recommend` with `{"text": "..."}` (and optional structured overrides such as
`"region"`, `"max_price"`, `"amenities"`, `"aspects"`), `GET /api/parse?text=...` to see how a sentence
is understood, `GET /api/hotels/{place_id}`, `GET /api/options`. Interactive docs at `/docs`.

## Deploying on Render

The repo includes a Render Blueprint (`render.yaml`).

1. Push the branch to GitHub and merge it into `main`.
2. In the Render dashboard choose **New > Blueprint**, connect the repo and confirm. Render reads
   `render.yaml`, installs `requirements.txt`, builds the SQLite database during the build
   (`python scripts/build_db.py`) and starts uvicorn.
3. When asked for `ANTHROPIC_API_KEY`, leave it blank unless you want the LLM parser
   (then also set `QUERY_PARSER=llm` under **Environment**).
4. Every push to `main` redeploys. The database is rebuilt from the files in `data/` on each deploy,
   so commit `data/aspects_llm.jsonl` if you ran the LLM extraction and want it used in production.

The free plan sleeps after 15 minutes without traffic; the first request afterwards takes up to a minute.

### Optional: LLM review extraction and query parsing

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python scripts/extract_aspects.py --backend llm --limit 50   # try 50 reviews first
python scripts/extract_aspects.py --backend llm              # the rest; cached in data/aspects_llm.jsonl
QUERY_PARSER=llm uvicorn app.main:app --reload               # parse sentences with Claude
```
Once the cache covers 90% of reviews, `build_db.py` uses it instead of the PyABSA output.

# 2. Tools & Packages

## Frameworks

- Scikit-learn
- Pandas
- Numpy
- Gensim
- FastAPI
- SQLite
- Bootstrap

## Languages

- Python
- SQL
- HTML/CSS

# 3. Data

## Data Collection

Data of destinations were scraped from the web using APIFY's python client were written to a json file.

## Data Cleaning

- The json data was then transform into three dataframes with: destination bio, destination metrics and destination reviews.
- Missing data points in some dataframes were filled out with manual searches.

## Data Modelling

- A database schema design for a normalized database
- The cleaned data is loaded into a SQLite database (`scripts/build_db.py`) with three tables: hotels, hotel_amenities and reviews. Amenity spellings, regions and price bands are normalised on load.

# 4. ML Model Training

To achieve the goal of the project, three models are required:

- ABSA model to generate category-aspect sentiments. This would be added to the input data for the recommender algorithms
- Content-based recommender algorithm. To recommend destinations based on user specified preference
- Knowledge-based recommender algorithm. To recommend destinations for the application's zero, based on pre-existing data and rankings.

The ABSA model is explained in the 'ABSA.md' file, while the other two are discussed below.

## Feature Engineering

The data table with description of each data has the prices, review ratings, gps coordinates and list of amenities(json).

- Prices: designated into bins to simplify categorization. Hotels without a listed price get their own "unknown" band and are still shown, with a label.
- List of amenities: normalised to a canonical vocabulary (spelling, case and synonyms) so form options always match the data.

## Content-based Recommender

- The traveller's sentence is parsed into a region, a price range, amenities and the review categories they care about (rules by default, Claude optionally).
- Score = 0.40 x amenities + 0.30 x reviews + 0.20 x rating + 0.10 x popularity, each scaled to 0-1. Amenities is the IDF-weighted share of requested amenities a hotel offers, so extra amenities never count against it. Reviews is the average score over the review categories the traveller cares about (rooms, cleanliness, food, service, location, ambience, pool and beach, value, facilities, quiet and safety), or overall review quality if they named none. Rating is a Bayesian average, so a few 5-star reviews cannot outrank hundreds of 4.6s.
- Category scores are smoothed positive shares: a hotel starts at the catalogue average for the category and moves towards its own share as mentions accumulate, so one glowing review does not beat 45 good ones out of 50.
- Outputs are in three forms: best matches, similar hotels outside the selected region, and hotels up to 1.5x the stated budget. Each result says why it is shown and quotes a review.

## Knowledge-based Recommender

- Module to be designed for destinations by 3 different rankings: best food, best ambience, budget friendly destinations with good sentiments.
- This feature is mainly based on the results of the ABSA model

# 5. Results

# 6. API Development

A FastAPI application reads from the SQLite database and serves both HTML pages and a JSON API.

- Integrated with Web application

# 7. Web Application

- This is the user interface for the target audience of the product. Built with HTML, CSS and Python.
- Mainly runs on FastAPI application

# 8. Future Development

1. Complete web application features
2. Complete Integration of API with web application
3. Add knowledge-based recommender for application's zero state
4. Integrate ABSA model API
5. Add destinations for dates and fun experiences
6. Build collaborative-filtering recommender based on user profiles
