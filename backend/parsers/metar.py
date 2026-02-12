from __future__ import annotations

import re
from typing import Optional

from backend.parsers.category import compute_flight_category

WEATHER_CODES = {
    "RA": "Rain",
    "SN": "Snow",
    "DZ": "Drizzle",
    "FG": "Fog",
    "BR": "Mist",
    "HZ": "Haze",
    "TS": "Thunderstorm",
    "SH": "Showers",
    "FZ": "Freezing",
    "PL": "Ice pellets",
    "GR": "Hail",
    "GS": "Small hail/snow pellets",
}


class MetarParser:
    WIND_RE = re.compile(r"^(\d{3}|VRB)(\d{2,3})(G(\d{2,3}))?KT$")
    VIS_SM_RE = re.compile(r"^(\d+)SM$")
    VIS_FRACTION_SM_RE = re.compile(r"^(\d/\d)SM$")
    CLOUD_RE = re.compile(r"^(FEW|SCT|BKN|OVC|VV)(\d{3}|///)")
    TEMP_DEW_RE = re.compile(r"^(M?\d{2})/(M?\d{2})$")
    ALTIMETER_RE = re.compile(r"^A(\d{4})$")
    QNH_RE = re.compile(r"^Q(\d{4})$")

    def parse(self, raw: str) -> dict:
        tokens = raw.split()
        obs_time = None
        wind = {
            "direction": None,
            "speed_kt": None,
            "gust_kt": None,
            "variable_from": None,
            "variable_to": None,
            "is_calm": False,
            "is_variable": False,
        }
        visibility_sm: Optional[float] = None
        weather = []
        clouds = []
        ceiling_ft: Optional[int] = None
        temp_c = None
        dewpoint_c = None
        altimeter_inhg = None
        qnh_hpa = None
        remarks_raw = None

        rmk_index = tokens.index("RMK") if "RMK" in tokens else None
        core_tokens = tokens[:rmk_index] if rmk_index is not None else tokens
        if rmk_index is not None:
            remarks_raw = " ".join(tokens[rmk_index + 1 :])

        for i, tok in enumerate(core_tokens):
            if tok.endswith("Z") and len(tok) == 7 and tok[:6].isdigit():
                obs_time = tok

            if tok == "00000KT":
                wind["is_calm"] = True
                wind["speed_kt"] = 0
                wind["direction"] = 0

            wm = self.WIND_RE.match(tok)
            if wm:
                direction, speed, _, gust = wm.groups()
                wind["direction"] = None if direction == "VRB" else int(direction)
                wind["is_variable"] = direction == "VRB"
                wind["speed_kt"] = int(speed)
                wind["gust_kt"] = int(gust) if gust else None

            if re.match(r"^\d{3}V\d{3}$", tok):
                low, high = tok.split("V")
                wind["variable_from"] = int(low)
                wind["variable_to"] = int(high)

            vis = self._parse_visibility(tok, core_tokens[i - 1] if i > 0 else None)
            if vis is not None:
                visibility_sm = vis

            if self._looks_like_weather(tok):
                weather.append(tok)

            cm = self.CLOUD_RE.match(tok)
            if cm:
                cover, height_token = cm.groups()
                height_ft = None if height_token == "///" else int(height_token) * 100
                clouds.append({"cover": cover, "height_ft": height_ft})
                if cover in {"BKN", "OVC", "VV"} and height_ft is not None:
                    ceiling_ft = height_ft if ceiling_ft is None else min(ceiling_ft, height_ft)

            tdm = self.TEMP_DEW_RE.match(tok)
            if tdm:
                temp_c = self._parse_signed_temp(tdm.group(1))
                dewpoint_c = self._parse_signed_temp(tdm.group(2))

            am = self.ALTIMETER_RE.match(tok)
            if am:
                altimeter_inhg = round(int(am.group(1)) / 100, 2)

            qm = self.QNH_RE.match(tok)
            if qm:
                qnh_hpa = int(qm.group(1))

        flight_category = compute_flight_category(ceiling_ft, visibility_sm)

        return {
            "raw": raw,
            "observation_time_z": obs_time,
            "wind": wind,
            "visibility_sm": visibility_sm,
            "visibility_m": self._sm_to_meters(visibility_sm),
            "weather": weather,
            "weather_decoded": [self.decode_weather_code(w) for w in weather],
            "clouds": clouds,
            "ceiling_ft": ceiling_ft,
            "temperature_c": temp_c,
            "dewpoint_c": dewpoint_c,
            "altimeter_inhg": altimeter_inhg,
            "qnh_hpa": qnh_hpa,
            "remarks_raw": remarks_raw,
            "remarks_decoded": self.decode_remarks(remarks_raw),
            "flight_category": flight_category,
        }

    def decode_weather_code(self, code: str) -> str:
        cleaned = code
        intensity = ""
        if cleaned.startswith("-"):
            intensity = "Light "
            cleaned = cleaned[1:]
        elif cleaned.startswith("+"):
            intensity = "Heavy "
            cleaned = cleaned[1:]

        parts = []
        i = 0
        while i < len(cleaned):
            piece = cleaned[i : i + 2]
            label = WEATHER_CODES.get(piece)
            if label:
                parts.append(label)
                i += 2
            else:
                i += 1
        return (intensity + " ".join(parts)).strip() if parts else code

    def decode_remarks(self, remarks_raw: Optional[str]) -> list[str]:
        if not remarks_raw:
            return []
        decoded = []
        if "AO1" in remarks_raw:
            decoded.append("AO1: Automated station without precipitation discriminator")
        if "AO2" in remarks_raw:
            decoded.append("AO2: Automated station with precipitation discriminator")

        slp_match = re.search(r"\bSLP(\d{3})\b", remarks_raw)
        if slp_match:
            slp_raw = int(slp_match.group(1))
            pressure = 1000 + (slp_raw / 10) if slp_raw < 500 else 900 + (slp_raw / 10)
            decoded.append(f"Sea-level pressure: {pressure:.1f} hPa")

        pkwnd_match = re.search(r"\bPK WND (\d{3})(\d{2,3})/(\d{2})(\d{2})\b", remarks_raw)
        if pkwnd_match:
            d, s, hh, mm = pkwnd_match.groups()
            decoded.append(f"Peak wind {d}@{s} kt at {hh}:{mm}Z")

        return decoded

    def _parse_visibility(self, token: str, prev_token: Optional[str]) -> Optional[float]:
        if token == "CAVOK":
            return 6.0

        whole_match = self.VIS_SM_RE.match(token)
        if whole_match:
            return float(whole_match.group(1))

        frac_match = self.VIS_FRACTION_SM_RE.match(token)
        if frac_match:
            num, den = frac_match.group(1).split("/")
            return float(num) / float(den)

        if token.endswith("SM") and prev_token and re.match(r"^\d+$", prev_token):
            frac_token = token[:-2]
            if re.match(r"^\d/\d$", frac_token):
                num, den = frac_token.split("/")
                return float(prev_token) + float(num) / float(den)
        return None

    def _looks_like_weather(self, token: str) -> bool:
        if token in {"NSW", "CAVOK"}:
            return True
        if token.startswith(("-", "+")):
            token = token[1:]
        return any(code in token for code in WEATHER_CODES)

    def _parse_signed_temp(self, tok: str) -> int:
        if tok.startswith("M"):
            return -int(tok[1:])
        return int(tok)

    def _sm_to_meters(self, sm: Optional[float]) -> Optional[int]:
        if sm is None:
            return None
        return int(round(sm * 1609.34))
