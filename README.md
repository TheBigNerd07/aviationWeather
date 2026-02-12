# Flight-Sim Weather Briefing

Pilot-style weather briefing app for flight simulation. Enter 1-4 ICAO airports (departure, destination, optional alternate, and additional airports), generate METAR/TAF briefing, and evaluate runway wind components.

## Tech Stack

- Backend: Python 3.12 + FastAPI
- Frontend: Vanilla HTML/CSS/JS (single page)
- Data source: NOAA/NWS AviationWeather.gov API (`/api/data/metar`, `/api/data/taf`)

## Features

- Fetch latest METAR and TAF per airport
- 60-second server cache to reduce API calls
- METAR decode:
  - Observation time (Zulu)
  - Wind (dir/speed/gust/variable)
  - Visibility
  - Weather phenomena
  - Cloud layers and computed ceiling (lowest BKN/OVC/VV)
  - Temperature/dewpoint
  - Altimeter (`A####`) or QNH (`Q####`)
  - Raw remarks + basic decode for AO1/AO2/SLP/PK WND
- Flight category classification (VFR/MVFR/IFR/LIFR)
- TAF block timeline parsing (BASE/FM/TEMPO/PROB/BECMG)
- Wind component calculator (headwind/tailwind/crosswind)
- TAF block wind quick-pick for runway component analysis
- Copy briefing text to clipboard and download JSON briefing snapshot
- Print-friendly kneeboard view (`Print / Save PDF`) for PDF export
- UTC clock + generated-at timestamp in UI
- Auto-refresh (1/2/5 min) with per-airport change highlighting
- Sim-focused NOTAM impact extraction (runway/taxiway/nav/lighting/procedure constraints)
- Airport metadata panel: elevation, runway list, ILS hint, and wind-based runway suggestions
- Per-airport risk score (GREEN/YELLOW/RED) with weighted heuristic reasons
- Conservative operational sim notes (heuristic, clearly labeled)
- Error handling for invalid ICAO, missing METAR/TAF, and provider/network issues

## Icon 404 Note

Browsers commonly request `/favicon.ico` and `/apple-touch-icon*.png` automatically.
This app now responds with `204 No Content` for those routes, so server logs stay clean.

## Project Layout

- `/backend`: API, provider abstraction, parsing, cache, tests
- `/frontend`: static UI

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
uvicorn backend.main:app --reload
```

Open: <http://127.0.0.1:8000>

## Test

```bash
pytest
```

## Example Airports

- `KBOI` (Boise)
- `KSLC` (Salt Lake City)
- `KSEA` (Seattle)
- `KDEN` (Denver)

## Limitations

- METAR/TAF parsing is robust for common structures but not a full ICAO grammar implementation.
- Remarks decoding intentionally covers only common quick-read items.
- NOTAM and airport metadata shape can vary by provider response; extraction is defensive and may be partial.
- Risk score is a heuristic for sim workload only, not an operational dispatch tool.
- If TAF is unavailable, app falls back to METAR-only briefing.

## ASCII Mock Output

```text
KBOI (departure) - VFR
METAR: KBOI 101753Z 21008KT 10SM FEW080 18/07 A3005 RMK AO2
Decoded: Wind 210@8kt, Vis 10SM, Ceiling none, Temp 18C, Alt 30.05
TAF timeline:
- BASE 1018/1118: VFR, wind 220@12kt, vis 6SM+, ceiling BKN060
- TEMPO 1020/1024: MVFR, wind ..., vis 4SM, ceiling BKN020, -RA
Operational notes:
- Heuristic guidance for simulation use only.
- Gust spread >=10kt ...
```
