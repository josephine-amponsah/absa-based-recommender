"""Request and response models for the JSON API."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.query_parser import ParsedQuery


class SearchRequest(BaseModel):
    """Either a sentence, structured fields, or both (structured fields override what the sentence said)."""
    text: Optional[str] = Field(None, examples=["Quiet beach hotel in Cape Coast with a pool, under $80 a night"])
    region: Optional[str] = None
    max_price: Optional[float] = None
    min_price: Optional[float] = None
    amenities: Optional[list[str]] = None
    aspects: Optional[list[str]] = None


class Highlight(BaseModel):
    category: str
    label: str
    mentions: int
    pos_share: float
    score: float
    quote: Optional[str]
    wanted: bool


class ReviewScore(BaseModel):
    category: str
    category_label: str
    score: int = Field(description="0-100")
    mentions: int
    estimated: bool = Field(description="Fewer than 3 mentions: mostly the catalogue average")


class BreakdownRow(BaseModel):
    label: str
    kind: str = Field(description="'amenity' or 'category'")
    has: Optional[bool] = Field(None, description="Whether the hotel lists the amenity (None for categories)")
    review: Optional[ReviewScore] = None


class RankedHotel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    place_id: str
    title: str
    city: Optional[str]
    region: str
    price: Optional[float]
    rating: Optional[float]
    reviews_count: int
    amenities: list[str]
    image_urls: list[str]
    match_score: float
    review_score: float
    bayes_rating: float
    score: float
    matched: list[str]
    missing: list[str]
    praised: list[Highlight]
    warned: list[Highlight]
    breakdown: list[BreakdownRow]
    reason: str


class RecommendationResponse(BaseModel):
    query: ParsedQuery
    understood: list[str]
    matches: list[RankedHotel]
    other_regions: list[RankedHotel]
    higher_budget: list[RankedHotel]
