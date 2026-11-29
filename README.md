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
  main.py          FastAPI routes: HTML pages and the JSON API
  recommender.py   ranking logic (pure functions, unit-tested)
  db.py            SQLite access, one read-only connection per request
  vocab.py         canonical amenities, price bands and regions
  schemas.py       request and response models
  config.py        paths and ranking weights
  templates/       Jinja pages (search, results, hotel detail)
scripts/build_db.py  builds data/hotels.db from the scraped JSON and CSV files
eval/                hand-labelled queries, labelling helper and NDCG evaluation
tests/               pytest suite
notebooks/           data collection, cleaning and ABSA experiments
data/                scraped and processed data
```

## Running locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/build_db.py          # creates data/hotels.db (SQLite)
uvicorn app.main:app --reload       # open http://127.0.0.1:8000
pytest                              # run the tests
```

JSON API: `POST /api/recommend` with `{"region": "Central Region", "budget": "51-70", "experience": ["pool"]}`,
`GET /api/hotels/{place_id}`, `GET /api/options`. Interactive docs at `/docs`.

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

- Score = 0.6 x match + 0.25 x rating + 0.15 x popularity, each scaled to 0-1. Match is the IDF-weighted share of requested experiences a hotel offers, so extra amenities never count against it. Rating is a Bayesian average, so a few 5-star reviews cannot outrank hundreds of 4.6s.
- Outputs are in three forms: best matches, similar hotels outside the selected region, and hotels one price band above budget. Each result says why it is shown.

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
