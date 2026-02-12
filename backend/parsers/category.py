from __future__ import annotations

from typing import Optional


CATEGORY_ORDER = ["VFR", "MVFR", "IFR", "LIFR"]


def category_from_ceiling(ceiling_ft: Optional[int]) -> str:
    if ceiling_ft is None:
        return "VFR"
    if ceiling_ft < 500:
        return "LIFR"
    if ceiling_ft < 1000:
        return "IFR"
    if ceiling_ft <= 3000:
        return "MVFR"
    return "VFR"


def category_from_visibility_sm(visibility_sm: Optional[float]) -> str:
    if visibility_sm is None:
        return "VFR"
    if visibility_sm < 1:
        return "LIFR"
    if visibility_sm < 3:
        return "IFR"
    if visibility_sm <= 5:
        return "MVFR"
    return "VFR"


def worst_category(*categories: str) -> str:
    return max(categories, key=lambda c: CATEGORY_ORDER.index(c))


def compute_flight_category(
    ceiling_ft: Optional[int], visibility_sm: Optional[float]
) -> str:
    return worst_category(
        category_from_ceiling(ceiling_ft),
        category_from_visibility_sm(visibility_sm),
    )
