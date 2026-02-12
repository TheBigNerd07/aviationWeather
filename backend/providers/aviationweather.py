from __future__ import annotations

from typing import Optional

import httpx

from backend.providers.base import AviationDataProvider


class AviationWeatherGovProvider(AviationDataProvider):
    """NOAA/NWS AviationWeather API provider.

    Uses https://aviationweather.gov/api/data endpoints.
    """

    BASE_URL = "https://aviationweather.gov/api/data"

    def __init__(self, timeout_seconds: float = 10.0):
        self.timeout_seconds = timeout_seconds

    async def _get_json(self, endpoint: str, icao: str):
        params = {"ids": icao, "format": "json"}
        url = f"{self.BASE_URL}/{endpoint}"
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            return response.json()

    async def _get_raw(self, endpoint: str, icao: str) -> Optional[str]:
        payload = await self._get_json(endpoint, icao)
        if not payload:
            return None
        first = payload[0]
        return first.get("rawOb") or first.get("rawTAF")

    async def fetch_latest_metar(self, icao: str) -> Optional[str]:
        return await self._get_raw("metar", icao)

    async def fetch_latest_taf(self, icao: str) -> Optional[str]:
        return await self._get_raw("taf", icao)

    async def fetch_notams(self, icao: str) -> list[dict]:
        try:
            payload = await self._get_json("notam", icao)
        except Exception:
            return []

        if not isinstance(payload, list):
            return []

        normalized = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            text = (
                item.get("all")
                or item.get("raw")
                or item.get("notam")
                or item.get("txt")
                or ""
            )
            normalized.append(
                {
                    "id": item.get("id") or item.get("number") or item.get("notamNumber"),
                    "text": str(text).strip(),
                    "effective": item.get("effective") or item.get("start"),
                    "expires": item.get("expires") or item.get("end"),
                }
            )
        return normalized

    async def fetch_airport_info(self, icao: str) -> Optional[dict]:
        try:
            payload = await self._get_json("airport", icao)
        except Exception:
            return None

        if not payload or not isinstance(payload, list):
            return None
        first = payload[0]
        if not isinstance(first, dict):
            return None
        return first
