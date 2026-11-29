"""FastAPI app: HTML pages for the form and results, plus a JSON API.

Run from the repo root:
    python scripts/build_db.py
    uvicorn app.main:app --reload
"""
from __future__ import annotations

import sqlite3
from typing import Optional

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import config, db
from app.recommender import recommend
from app.schemas import RecommendationResponse, UserInput
from app.vocab import BAND_LABELS, EXPERIENCE_GROUPS

app = FastAPI(title="Ghana Hotel Recommender", version="1.0.0")
app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
templates = Jinja2Templates(directory=config.TEMPLATES_DIR)


@app.exception_handler(db.DatabaseMissing)
def _db_missing(request: Request, exc: db.DatabaseMissing):
    return JSONResponse(status_code=503, content={"error": str(exc)})


@app.exception_handler(sqlite3.Error)
def _db_error(request: Request, exc: sqlite3.Error):
    return JSONResponse(status_code=503, content={"error": f"Database error: {exc}"})


def _clean(value: Optional[str]) -> Optional[str]:
    """Blank or 'any' form values mean no filter."""
    if value is None:
        return None
    value = value.strip()
    return None if value == "" or value.lower() == "any" else value


def _form_options(conn: sqlite3.Connection) -> dict:
    return {"regions": db.fetch_regions(conn), "budgets": BAND_LABELS, "experience": EXPERIENCE_GROUPS}


def _run(conn: sqlite3.Connection, query: UserInput) -> dict:
    hotels = db.fetch_hotels(conn)
    return recommend(hotels, region=query.region, budget=query.budget, experience=query.experience)


# --- HTML pages ---------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def home(request: Request, conn: sqlite3.Connection = Depends(db.get_conn)):
    return templates.TemplateResponse(request, "index.html", {"options": _form_options(conn), "query": None})


@app.post("/recommendation", response_class=HTMLResponse)
def recommendation_page(
    request: Request,
    region: Optional[str] = Form(None),
    budget: Optional[str] = Form(None),
    experience: list[str] = Form(default=[]),
    conn: sqlite3.Connection = Depends(db.get_conn),
):
    query = UserInput(region=_clean(region), budget=_clean(budget), experience=experience)
    results = _run(conn, query)
    return templates.TemplateResponse(
        request, "results.html", {"options": _form_options(conn), "query": query, "results": results}
    )


@app.get("/hotels/{place_id}", response_class=HTMLResponse)
def hotel_page(request: Request, place_id: str, conn: sqlite3.Connection = Depends(db.get_conn)):
    hotel = db.fetch_hotel(conn, place_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    reviews = db.fetch_reviews(conn, place_id)
    return templates.TemplateResponse(request, "hotel.html", {"hotel": hotel, "reviews": reviews})


# --- JSON API -----------------------------------------------------------------------

@app.post("/api/recommend", response_model=RecommendationResponse)
def recommend_api(query: UserInput, conn: sqlite3.Connection = Depends(db.get_conn)):
    query = UserInput(region=_clean(query.region), budget=_clean(query.budget), experience=query.experience)
    return {"query": query, **_run(conn, query)}


@app.get("/api/hotels/{place_id}")
def hotel_api(place_id: str, conn: sqlite3.Connection = Depends(db.get_conn)):
    hotel = db.fetch_hotel(conn, place_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return {**hotel, "reviews": db.fetch_reviews(conn, place_id)}


@app.get("/api/options")
def options_api(conn: sqlite3.Connection = Depends(db.get_conn)):
    return _form_options(conn)


@app.get("/health")
def health():
    return {"status": "ok", "db": str(config.DB_PATH), "db_exists": config.DB_PATH.exists()}
