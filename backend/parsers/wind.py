from __future__ import annotations

import math
from typing import Optional


def normalize_runway_heading(runway_heading: Optional[int], runway_number: Optional[int]) -> Optional[int]:
    if runway_heading is not None:
        return runway_heading % 360
    if runway_number is None:
        return None
    if runway_number == 36:
        return 360
    return (runway_number % 36) * 10


def compute_wind_components(
    wind_dir: Optional[int], wind_speed: Optional[int], runway_heading: int
) -> dict:
    if wind_speed is None:
        return {
            "headwind_kt": None,
            "tailwind_kt": None,
            "crosswind_kt": None,
            "crosswind_from": None,
            "note": "No wind speed available.",
        }

    if wind_dir is None:
        return {
            "headwind_kt": None,
            "tailwind_kt": None,
            "crosswind_kt": None,
            "crosswind_from": None,
            "note": "Wind direction is variable or calm; components are not deterministic.",
        }

    angle = math.radians((wind_dir - runway_heading + 540) % 360 - 180)
    headwind = wind_speed * math.cos(angle)
    crosswind = wind_speed * math.sin(angle)

    result = {
        "headwind_kt": round(max(headwind, 0), 1),
        "tailwind_kt": round(abs(min(headwind, 0)), 1),
        "crosswind_kt": round(abs(crosswind), 1),
        "crosswind_from": "left" if crosswind < 0 else "right",
        "note": None,
    }
    return result
