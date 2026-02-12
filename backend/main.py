from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.models import BriefingRequest, BriefingResponse, RunwayComponentRequest
from backend.parsers.wind import compute_wind_components, normalize_runway_heading
from backend.providers.aviationweather import AviationWeatherGovProvider
from backend.services.briefing import BriefingService

app = FastAPI(title="Flight-Sim Weather Briefing")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

provider = AviationWeatherGovProvider()
briefing_service = BriefingService(provider=provider, cache_ttl=60)

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    # Browsers often auto-request this even when not explicitly configured.
    return Response(status_code=204)


@app.get("/apple-touch-icon.png", include_in_schema=False)
def apple_touch_icon():
    return Response(status_code=204)


@app.get("/apple-touch-icon-precomposed.png", include_in_schema=False)
def apple_touch_icon_precomposed():
    return Response(status_code=204)


@app.post("/api/briefing", response_model=BriefingResponse)
async def generate_briefing(payload: BriefingRequest):
    units = (payload.units or "US").upper()
    if units not in {"US", "METRIC"}:
        units = "US"

    airports: list[tuple[str, str]] = [
        (payload.departure, "departure"),
        (payload.destination, "destination"),
    ]

    if payload.alternate:
        airports.append((payload.alternate, "alternate"))

    for extra in payload.additional_airports:
        if extra.strip():
            airports.append((extra.strip(), "enroute"))

    deduped = []
    seen = set()
    for icao, role in airports:
        key = icao.strip().upper()
        if key not in seen:
            seen.add(key)
            deduped.append((key, role))

    briefing_items = []
    for icao, role in deduped[:4]:
        briefing_items.append(await briefing_service.build_for_airport(icao, role))

    return BriefingResponse(
        units=units,
        generated_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"),
        airports=briefing_items,
    )


@app.post("/api/runway-components")
def runway_components(payload: RunwayComponentRequest):
    heading = normalize_runway_heading(payload.runway_heading, payload.runway_number)
    if heading is None:
        return {"error": "Provide runway heading or runway number."}

    if heading == 360:
        heading = 0

    return compute_wind_components(payload.wind_dir, payload.wind_speed, heading)
