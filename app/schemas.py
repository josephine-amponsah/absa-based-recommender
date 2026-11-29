"""Request and response models for the JSON API."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class UserInput(BaseModel):
    region: Optional[str] = Field(None, description="Region name, or None for any region")
    budget: Optional[str] = Field(None, description="Price band such as '51-70', or None for any")
    experience: list[str] = Field(default_factory=list, description="Canonical amenity labels")


class RankedHotel(BaseModel):
    place_id: str
    title: str
    city: Optional[str]
    region: str
    price: Optional[float]
    price_band: str
    rating: Optional[float]
    reviews_count: int
    amenities: list[str]
    image_urls: list[str]
    match_score: float
    bayes_rating: float
    score: float
    matched: list[str]
    missing: list[str]
    reason: str


class RecommendationResponse(BaseModel):
    query: UserInput
    matches: list[RankedHotel]
    other_regions: list[RankedHotel]
    higher_budget: list[RankedHotel]
