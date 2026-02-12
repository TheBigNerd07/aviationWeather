from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class BriefingRequest(BaseModel):
    departure: str = Field(..., min_length=4, max_length=4)
    destination: str = Field(..., min_length=4, max_length=4)
    alternate: Optional[str] = Field(default=None, min_length=4, max_length=4)
    additional_airports: List[str] = Field(default_factory=list)
    units: str = Field(default="US")


class RunwayComponentRequest(BaseModel):
    wind_dir: Optional[int] = None
    wind_speed: Optional[int] = None
    runway_heading: Optional[int] = None
    runway_number: Optional[int] = None


class AirportBriefingError(BaseModel):
    code: str
    message: str


class AirportBriefing(BaseModel):
    icao: str
    role: str
    metar_raw: Optional[str] = None
    taf_raw: Optional[str] = None
    metar_decoded: Optional[dict] = None
    taf_timeline: List[dict] = Field(default_factory=list)
    flight_category: Optional[str] = None
    risk: Optional[dict] = None
    airport_metadata: Optional[dict] = None
    notams: List[dict] = Field(default_factory=list)
    notam_operational_impacts: List[str] = Field(default_factory=list)
    operational_notes: List[str] = Field(default_factory=list)
    errors: List[AirportBriefingError] = Field(default_factory=list)


class BriefingResponse(BaseModel):
    units: str
    generated_at_utc: str
    airports: List[AirportBriefing]
