from __future__ import annotations

import asyncio
import re
from typing import Iterable, Optional

from backend.models import AirportBriefing, AirportBriefingError
from backend.parsers.metar import MetarParser
from backend.parsers.taf import TafParser
from backend.providers.base import AviationDataProvider
from backend.services.cache import TTLCache

ICAO_RE = re.compile(r"^[A-Z]{4}$")
RUNWAY_IDENT_RE = re.compile(r"\b(\d{2}[LCR]?)[/\-]?(\d{2}[LCR]?)?\b")


class BriefingService:
    def __init__(self, provider: AviationDataProvider, cache_ttl: int = 60):
        self.provider = provider
        self.cache = TTLCache(ttl_seconds=cache_ttl)
        self.metar_parser = MetarParser()
        self.taf_parser = TafParser()

    async def build_for_airport(self, icao: str, role: str) -> AirportBriefing:
        icao = icao.strip().upper()
        errors: list[AirportBriefingError] = []
        metar_raw = None
        taf_raw = None
        notams: list[dict] = []
        airport_info: dict | None = None

        if not ICAO_RE.match(icao):
            return AirportBriefing(
                icao=icao,
                role=role,
                errors=[
                    AirportBriefingError(
                        code="INVALID_ICAO",
                        message="ICAO must be exactly 4 letters (A-Z).",
                    )
                ],
            )

        try:
            metar_raw, taf_raw, notams, airport_info = await asyncio.gather(
                self._get_or_fetch(f"metar:{icao}", self.provider.fetch_latest_metar, icao),
                self._get_or_fetch(f"taf:{icao}", self.provider.fetch_latest_taf, icao),
                self._get_or_fetch(f"notam:{icao}", self.provider.fetch_notams, icao),
                self._get_or_fetch(f"airport:{icao}", self.provider.fetch_airport_info, icao),
            )
        except Exception:
            return AirportBriefing(
                icao=icao,
                role=role,
                errors=[
                    AirportBriefingError(
                        code="NETWORK_ERROR",
                        message="Failed to fetch weather data from provider.",
                    )
                ],
            )

        metar_decoded = None
        flight_category = None
        if metar_raw:
            metar_decoded = self.metar_parser.parse(metar_raw)
            flight_category = metar_decoded.get("flight_category")
        else:
            errors.append(
                AirportBriefingError(
                    code="NO_METAR",
                    message="No METAR available for this airport.",
                )
            )

        taf_timeline = []
        if taf_raw:
            parsed_taf = self.taf_parser.parse(taf_raw)
            taf_timeline = parsed_taf.get("timeline", [])
        else:
            errors.append(
                AirportBriefingError(
                    code="NO_TAF",
                    message="TAF not available.",
                )
            )

        airport_metadata = self._extract_airport_metadata(airport_info, metar_decoded)
        notam_impacts = self._extract_notam_impacts(notams)
        risk = self._compute_risk(metar_decoded, taf_timeline, notam_impacts)
        notes = self._operational_notes(metar_decoded, taf_timeline, notam_impacts, risk)

        return AirportBriefing(
            icao=icao,
            role=role,
            metar_raw=metar_raw,
            taf_raw=taf_raw,
            metar_decoded=metar_decoded,
            taf_timeline=taf_timeline,
            flight_category=flight_category,
            risk=risk,
            airport_metadata=airport_metadata,
            notams=notams[:10],
            notam_operational_impacts=notam_impacts,
            operational_notes=notes,
            errors=errors,
        )

    async def _get_or_fetch(self, cache_key: str, method, icao: str):
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        value = await method(icao)
        self.cache.set(cache_key, value)
        return value

    def _operational_notes(
        self,
        metar: dict | None,
        taf_timeline: Iterable[dict],
        notam_impacts: list[str],
        risk: dict,
    ) -> list[str]:
        notes = ["Heuristic guidance for simulation use only; not for real-world flight decisions."]
        if risk:
            notes.append(
                f"Current sim risk: {risk.get('level')} ({risk.get('score')}/100). {risk.get('summary')}"
            )

        if not metar:
            notes.append("METAR unavailable; brief using TAF and in-sim weather tools.")
            return notes

        wind = metar.get("wind", {})
        speed = wind.get("speed_kt")
        gust = wind.get("gust_kt")
        if speed and speed >= 20:
            notes.append("Sustained strong surface winds expected; anticipate higher workload on takeoff/landing.")
        if gust and speed and (gust - speed) >= 10:
            notes.append("Gust spread >=10kt; expect noticeable speed fluctuations on approach.")

        ceiling = metar.get("ceiling_ft")
        vis = metar.get("visibility_sm")
        if ceiling is not None and ceiling < 1000:
            notes.append("Low ceiling may require instrument departure/arrival procedures in sim.")
        if vis is not None and vis < 3:
            notes.append("Reduced visibility reported; verify approach minima and lighting setup in sim.")

        weather_codes = " ".join(metar.get("weather", []))
        if "TS" in weather_codes:
            notes.append("Convective weather indicated (TS); expect turbulence and rapid wind shifts.")
        if any(code in weather_codes for code in ["RA", "SN", "DZ", "FZ"]):
            notes.append("Precipitation present; expect degraded braking action simulation and reduced cues.")

        temp_c = metar.get("temperature_c")
        if temp_c is not None and -2 <= temp_c <= 3 and any(code in weather_codes for code in ["RA", "DZ", "SN", "FZ"]):
            notes.append("Temperature near freezing with precipitation; potential icing risk in climb/descent.")

        for block in taf_timeline:
            if block.get("flight_category") in {"IFR", "LIFR"}:
                notes.append("TAF includes IFR/LIFR periods; consider fuel/time buffers in scenario setup.")
                break

        if notam_impacts:
            notes.append("Operational NOTAM impacts detected; review runway/NAVAID/approach availability for realism.")

        return notes

    def _extract_notam_impacts(self, notams: list[dict]) -> list[str]:
        impacts = []
        for n in notams[:30]:
            text = (n.get("text") or "").upper()
            if not text:
                continue

            if "RWY" in text and any(term in text for term in ["CLSD", "CLOSED", "UNSERVICEABLE", "WIP"]):
                impacts.append("Runway closure or work in progress indicated.")
            if "TWY" in text and any(term in text for term in ["CLSD", "CLOSED", "UNSERVICEABLE"]):
                impacts.append("Taxiway closure/restriction indicated.")
            if any(term in text for term in ["ILS", "GS", "LOC", "DME", "VOR", "NDB"]) and any(
                term in text for term in ["U/S", "UNSERVICEABLE", "OUT OF SERVICE", "NOT AVBL"]
            ):
                impacts.append("Navigation aid outage reported (ILS/LOC/GS/DME/VOR/NDB).")
            if any(term in text for term in ["PAPI", "VASI", "ALS", "MALSR", "RCLL", "REIL", "LIGHT"]) and any(
                term in text for term in ["U/S", "UNSERVICEABLE", "OUT", "NOT AVBL"]
            ):
                impacts.append("Approach/runway lighting limitations reported.")
            if any(term in text for term in ["APCH", "PROC"]) and any(term in text for term in ["NA", "SUSPENDED"]):
                impacts.append("Instrument approach/procedure restriction reported.")

        deduped = []
        for i in impacts:
            if i not in deduped:
                deduped.append(i)
        return deduped[:6]

    def _extract_airport_metadata(self, airport_info: Optional[dict], metar_decoded: Optional[dict]) -> Optional[dict]:
        if not airport_info:
            return None

        runways = self._extract_runways(airport_info)
        wind_dir = None
        if metar_decoded:
            wind_dir = metar_decoded.get("wind", {}).get("direction")

        suggestions = self._preferred_runways(runways, wind_dir)

        return {
            "name": airport_info.get("name") or airport_info.get("site") or airport_info.get("city"),
            "elevation_ft": airport_info.get("elev") or airport_info.get("elevation_ft"),
            "latitude": airport_info.get("lat") or airport_info.get("latitude"),
            "longitude": airport_info.get("lon") or airport_info.get("longitude"),
            "runways": runways,
            "has_ils": self._has_ils(airport_info),
            "preferred_runways": suggestions,
        }

    def _extract_runways(self, airport_info: dict) -> list[dict]:
        runways: list[dict] = []

        for key in ["runways", "rwys", "rwy", "runway"]:
            value = airport_info.get(key)
            if isinstance(value, list):
                for rw in value:
                    if not isinstance(rw, dict):
                        continue
                    ident = str(rw.get("id") or rw.get("name") or rw.get("ident") or rw.get("designation") or "").strip()
                    length_ft = rw.get("length_ft") or rw.get("length") or rw.get("len")
                    heading = rw.get("heading") or rw.get("hdg")
                    if ident:
                        runways.append({
                            "ident": ident,
                            "length_ft": int(length_ft) if self._is_int_like(length_ft) else None,
                            "heading": int(heading) if self._is_int_like(heading) else self._heading_from_ident(ident),
                        })

        if runways:
            return runways

        # Fallback: parse runway-like tokens from provider text fields.
        as_text = " ".join(str(v) for v in airport_info.values() if isinstance(v, (str, int, float)))
        for m in RUNWAY_IDENT_RE.finditer(as_text):
            ident1 = m.group(1)
            if ident1 and self._heading_from_ident(ident1) is not None:
                runways.append({"ident": ident1, "length_ft": None, "heading": self._heading_from_ident(ident1)})
            ident2 = m.group(2)
            if ident2 and self._heading_from_ident(ident2) is not None:
                runways.append({"ident": ident2, "length_ft": None, "heading": self._heading_from_ident(ident2)})

        unique = []
        seen = set()
        for rw in runways:
            ident = rw["ident"]
            if ident not in seen:
                seen.add(ident)
                unique.append(rw)
        return unique[:12]

    def _has_ils(self, airport_info: dict) -> bool:
        text = " ".join(str(v).upper() for v in airport_info.values() if isinstance(v, (str, int, float)))
        return "ILS" in text

    def _preferred_runways(self, runways: list[dict], wind_dir: Optional[int]) -> list[dict]:
        if not runways:
            return []

        scored = []
        for rw in runways:
            heading = rw.get("heading")
            if heading is None:
                continue
            if wind_dir is None:
                score = 0
            else:
                delta = abs((wind_dir - heading + 180) % 360 - 180)
                score = 180 - delta  # Higher score means more headwind aligned.
            scored.append({
                "ident": rw.get("ident"),
                "heading": heading,
                "length_ft": rw.get("length_ft"),
                "wind_alignment_score": round(score, 1),
            })

        scored.sort(key=lambda x: (x["wind_alignment_score"], x.get("length_ft") or 0), reverse=True)
        return scored[:3]

    def _compute_risk(
        self,
        metar: Optional[dict],
        taf_timeline: Iterable[dict],
        notam_impacts: list[str],
    ) -> dict:
        score = 0
        reasons = []

        if not metar:
            score += 30
            reasons.append("METAR unavailable")
        else:
            category = metar.get("flight_category")
            if category == "MVFR":
                score += 20
                reasons.append("Current MVFR")
            elif category == "IFR":
                score += 35
                reasons.append("Current IFR")
            elif category == "LIFR":
                score += 50
                reasons.append("Current LIFR")

            wind = metar.get("wind", {})
            speed = wind.get("speed_kt") or 0
            gust = wind.get("gust_kt") or 0
            if speed >= 20:
                score += 15
                reasons.append("Strong sustained wind")
            if gust >= 30 or (gust and (gust - speed) >= 10):
                score += 12
                reasons.append("Gusty surface wind")

            weather = " ".join(metar.get("weather", []))
            if "TS" in weather:
                score += 18
                reasons.append("Convective weather")
            if any(code in weather for code in ["RA", "SN", "DZ", "FZ"]):
                score += 8
                reasons.append("Precipitation")

            temp_c = metar.get("temperature_c")
            if temp_c is not None and -2 <= temp_c <= 3 and any(
                code in weather for code in ["RA", "DZ", "SN", "FZ"]
            ):
                score += 10
                reasons.append("Potential icing band")

        worst_taf = "VFR"
        for block in taf_timeline:
            cat = block.get("flight_category", "VFR")
            if cat == "LIFR":
                worst_taf = "LIFR"
                break
            if cat == "IFR" and worst_taf not in {"IFR", "LIFR"}:
                worst_taf = "IFR"
            if cat == "MVFR" and worst_taf == "VFR":
                worst_taf = "MVFR"

        if worst_taf == "MVFR":
            score += 8
            reasons.append("TAF includes MVFR")
        elif worst_taf == "IFR":
            score += 15
            reasons.append("TAF includes IFR")
        elif worst_taf == "LIFR":
            score += 22
            reasons.append("TAF includes LIFR")

        if notam_impacts:
            score += min(20, 6 + len(notam_impacts) * 3)
            reasons.append("Operational NOTAM impacts")

        score = min(100, score)
        if score < 30:
            level = "GREEN"
            summary = "Lower complexity expected for normal sim ops."
        elif score < 60:
            level = "YELLOW"
            summary = "Moderate complexity; increased workload likely."
        else:
            level = "RED"
            summary = "High complexity; plan conservative margins."

        return {
            "score": score,
            "level": level,
            "summary": summary,
            "reasons": reasons[:6],
        }

    def _heading_from_ident(self, ident: str) -> Optional[int]:
        ident = ident.strip().upper()
        m = re.match(r"^(\d{2})[LCR]?$", ident)
        if not m:
            return None
        n = int(m.group(1))
        if n == 36:
            return 360
        return n * 10

    def _is_int_like(self, value) -> bool:
        try:
            int(value)
            return True
        except (TypeError, ValueError):
            return False
