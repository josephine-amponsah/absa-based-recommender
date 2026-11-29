"""FastAPI app: a chat-style search page plus a JSON API.

Run from the repo root:
    python scripts/build_db.py          # builds the database and scores review categories
    uvicorn app.main:app --reload
"""
from __future__ import annotations

import sqlite3
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import config, db
from app.aspects import CATEGORIES
from app.query_parser import ALL_AMENITIES, ParsedQuery, parse
from app.recommender import recommend
from app.schemas import RecommendationResponse, SearchRequest

app = FastAPI(title="Ghana Hotel Recommender", version="2.0.0")
app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
templates = Jinja2Templates(directory=config.TEMPLATES_DIR)

QUESTION = "What kind of hotel amenities do you want and what's your budget?"
EXAMPLES = [
    "A quiet beach resort in Cape Coast with a pool and good food, under $80 a night",
    "Cheap place in Accra with free Wi-Fi and breakfast",
    "Family-friendly hotel near the mountains in the Volta Region, around 60 dollars",
    "Luxury spa hotel with a gym and great service",
]


@app.exception_handler(db.DatabaseMissing)
def _db_missing(request: Request, exc: db.DatabaseMissing):
    return JSONResponse(status_code=503, content={"error": str(exc)})


@app.exception_handler(sqlite3.Error)
def _db_error(request: Request, exc: sqlite3.Error):
    return JSONResponse(status_code=503, content={"error": f"Database error: {exc}"})


def _search(conn: sqlite3.Connection, query: ParsedQuery) -> dict:
    results = recommend(
        db.fetch_hotels(conn), region=query.region, max_price=query.max_price, min_price=query.min_price,
        amenities=query.amenities, aspects=query.aspects, priors=db.fetch_priors(conn),
    )
    return {"query": query, "understood": query.summary(), **results}


def _build_query(req: SearchRequest) -> ParsedQuery:
    query = parse(req.text) if req.text and req.text.strip() else ParsedQuery()
    overrides = {k: v for k, v in req.model_dump(exclude={"text"}).items() if v is not None}
    if overrides.get("amenities") is not None:
        overrides["amenities"] = [a for a in overrides["amenities"] if a in ALL_AMENITIES]
    if overrides.get("aspects") is not None:
        overrides["aspects"] = [a for a in overrides["aspects"] if a in CATEGORIES]
    return query.model_copy(update=overrides)


# --- HTML pages ---------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "chat.html", {"question": QUESTION, "examples": EXAMPLES,
                                                            "text": "", "results": None})


@app.post("/search", response_class=HTMLResponse)
def search_page(request: Request, text: str = Form(""), conn: sqlite3.Connection = Depends(db.get_conn)):
    if not text.strip():
        return RedirectResponse("/", status_code=303)
    results = _search(conn, _build_query(SearchRequest(text=text)))
    return templates.TemplateResponse(request, "chat.html", {"question": QUESTION, "examples": EXAMPLES,
                                                            "text": text, "results": results})


@app.get("/hotels/{place_id}", response_class=HTMLResponse)
def hotel_page(request: Request, place_id: str, conn: sqlite3.Connection = Depends(db.get_conn)):
    hotel = db.fetch_hotel(conn, place_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    aspects = [
        {"key": key, "label": label, **hotel["aspects"][key]}
        for key, label in CATEGORIES.items() if key in hotel["aspects"]
    ]
    return templates.TemplateResponse(request, "hotel.html", {
        "hotel": hotel, "aspects": aspects, "reviews": db.fetch_reviews(conn, place_id)})


# --- JSON API -----------------------------------------------------------------------

@app.post("/api/recommend", response_model=RecommendationResponse)
def recommend_api(req: SearchRequest, conn: sqlite3.Connection = Depends(db.get_conn)):
    return _search(conn, _build_query(req))


@app.get("/api/parse", response_model=ParsedQuery)
def parse_api(text: str):
    """See how a sentence is understood, without searching."""
    return parse(text)


@app.get("/api/hotels/{place_id}")
def hotel_api(place_id: str, conn: sqlite3.Connection = Depends(db.get_conn)):
    hotel = db.fetch_hotel(conn, place_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return {**hotel, "reviews": db.fetch_reviews(conn, place_id)}


@app.get("/api/options")
def options_api(conn: sqlite3.Connection = Depends(db.get_conn)):
    return {"regions": db.fetch_regions(conn), "amenities": ALL_AMENITIES, "aspects": CATEGORIES}


@app.get("/health")
def health():
    return {"status": "ok", "db": str(config.DB_PATH), "db_exists": config.DB_PATH.exists()}
