from typing import Literal
from pydantic import BaseModel, Field, model_validator

City = Literal["Cairo", "Alexandria", "Luxor"]

class Trip(BaseModel):
    destination: City
    budget: int = Field(gt=0, le=1_000_000, description="Total group budget in EGP")
    days: int = Field(ge=1, le=7)
    travelers: int = Field(ge=1, le=8)
    interests: list[str] = Field(min_length=1, max_length=8)
    pace: Literal["relaxed", "balanced", "packed"] = "balanced"

class Attraction(BaseModel):
    id: str
    city: City
    name: str
    tags: list[str]
    zone: str
    ticket: int = Field(ge=0)
    duration: int = Field(gt=0)
    opens: int
    closes: int

class Hotel(BaseModel):
    id: str
    city: City
    name: str
    zone: str
    nightly: int = Field(gt=0)
    capacity: int = Field(gt=0)

class Transport(BaseModel):
    minutes: int = Field(gt=0)
    cost_per_person: int = Field(ge=0)

class Visit(BaseModel):
    attraction_id: str
    start: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")

class Day(BaseModel):
    day: int = Field(ge=1)
    visits: list[Visit] = Field(min_length=1, max_length=6)

class Plan(BaseModel):
    hotel_id: str | None = Field(default=None, description="Null for one-day trips only")
    days: list[Day] = Field(min_length=1, max_length=7)
    source_ids: list[str] = Field(min_length=1, max_length=12, description="Exact chunk IDs from retrieve_travel_info")

class BudgetItem(BaseModel):
    accommodation: int = Field(ge=0)
    food: int = Field(ge=0)
    transport: int = Field(ge=0)
    activities: int = Field(ge=0)
    reserve: int = Field(ge=0)
    total: int = Field(ge=0)
    remaining: int

class Validation(BaseModel):
    valid: bool
    issues: list[str]
    warnings: list[str] = []
    budget: BudgetItem | None = None
