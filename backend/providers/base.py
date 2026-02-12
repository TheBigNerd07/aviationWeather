from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional


class AviationDataProvider(ABC):
    @abstractmethod
    async def fetch_latest_metar(self, icao: str) -> Optional[str]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_latest_taf(self, icao: str) -> Optional[str]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_notams(self, icao: str) -> list[dict]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_airport_info(self, icao: str) -> Optional[dict]:
        raise NotImplementedError
