from __future__ import annotations

import re
from typing import Optional

from backend.parsers.category import compute_flight_category


class TafParser:
    START_MARKERS = ("FM", "TEMPO", "PROB", "BECMG")

    def parse(self, raw_taf: str) -> dict:
        tokens = raw_taf.replace("\n", " ").split()
        cleaned_tokens = [t for t in tokens if t != "TAF"]

        station = cleaned_tokens[0] if cleaned_tokens else None
        issue_time = next((t for t in cleaned_tokens if re.match(r"^\d{6}Z$", t)), None)
        validity = next((t for t in cleaned_tokens if re.match(r"^\d{4}/\d{4}$", t)), None)

        idx_start = 0
        if validity and validity in cleaned_tokens:
            idx_start = cleaned_tokens.index(validity) + 1

        forecast_tokens = cleaned_tokens[idx_start:]
        blocks = self._split_blocks(forecast_tokens)

        timeline = []
        for block in blocks:
            parsed_block = self._parse_block(block)
            timeline.append(parsed_block)

        return {
            "raw": raw_taf,
            "station": station,
            "issue_time_z": issue_time,
            "validity": validity,
            "timeline": timeline,
        }

    def _split_blocks(self, tokens: list[str]) -> list[list[str]]:
        blocks: list[list[str]] = []
        current: list[str] = []
        for tok in tokens:
            is_marker = tok.startswith(self.START_MARKERS)
            if is_marker and current:
                blocks.append(current)
                current = [tok]
            else:
                current.append(tok)
        if current:
            blocks.append(current)
        return blocks

    def _parse_block(self, block_tokens: list[str]) -> dict:
        if not block_tokens:
            return {}

        label = "BASE"
        time_range = ""
        start_idx = 0

        first = block_tokens[0]
        if first.startswith("FM"):
            label = "FM"
            time_range = first[2:]
            start_idx = 1
        elif first.startswith("TEMPO"):
            label = "TEMPO"
            if len(block_tokens) > 1 and re.match(r"^\d{4}/\d{4}$", block_tokens[1]):
                time_range = block_tokens[1]
                start_idx = 2
            else:
                start_idx = 1
        elif first.startswith("PROB"):
            label = first
            if len(block_tokens) > 1 and re.match(r"^\d{4}/\d{4}$", block_tokens[1]):
                time_range = block_tokens[1]
                start_idx = 2
            else:
                start_idx = 1
        elif first.startswith("BECMG"):
            label = "BECMG"
            if len(block_tokens) > 1 and re.match(r"^\d{4}/\d{4}$", block_tokens[1]):
                time_range = block_tokens[1]
                start_idx = 2
            else:
                start_idx = 1

        payload = block_tokens[start_idx:]

        wind_dir: Optional[int] = None
        wind_speed: Optional[int] = None
        wind_gust: Optional[int] = None
        visibility_sm: Optional[float] = None
        ceiling_ft: Optional[int] = None
        clouds = []
        weather = []

        for tok in payload:
            wm = re.match(r"^(\d{3}|VRB)(\d{2,3})(G(\d{2,3}))?KT$", tok)
            if wm:
                d, s, _, g = wm.groups()
                wind_dir = None if d == "VRB" else int(d)
                wind_speed = int(s)
                wind_gust = int(g) if g else None
                continue

            vis = self._parse_vis(tok)
            if vis is not None:
                visibility_sm = vis
                continue

            cm = re.match(r"^(FEW|SCT|BKN|OVC|VV)(\d{3}|///)", tok)
            if cm:
                cover, h = cm.groups()
                h_ft = None if h == "///" else int(h) * 100
                clouds.append({"cover": cover, "height_ft": h_ft})
                if cover in {"BKN", "OVC", "VV"} and h_ft is not None:
                    ceiling_ft = h_ft if ceiling_ft is None else min(ceiling_ft, h_ft)
                continue

            if self._looks_like_weather(tok):
                weather.append(tok)

        category = compute_flight_category(ceiling_ft, visibility_sm)
        wind_text = self._fmt_wind(wind_dir, wind_speed, wind_gust)

        return {
            "label": label,
            "time_range": time_range,
            "wind": {
                "direction": wind_dir,
                "speed_kt": wind_speed,
                "gust_kt": wind_gust,
            },
            "wind_text": wind_text,
            "visibility_sm": visibility_sm,
            "ceiling_ft": ceiling_ft,
            "clouds": clouds,
            "weather": weather,
            "flight_category": category,
            "summary": self._summary_text(label, time_range, category, wind_text, visibility_sm, ceiling_ft, weather),
        }

    def _parse_vis(self, tok: str) -> Optional[float]:
        if tok == "P6SM":
            return 6.0
        if tok.endswith("SM"):
            raw = tok[:-2]
            if re.match(r"^\d+$", raw):
                return float(raw)
            if re.match(r"^\d/\d$", raw):
                n, d = raw.split("/")
                return float(n) / float(d)
            if re.match(r"^\d+\s\d/\d$", raw):
                whole, frac = raw.split()
                n, d = frac.split("/")
                return float(whole) + float(n) / float(d)
        return None

    def _looks_like_weather(self, tok: str) -> bool:
        if tok in {"NSW"}:
            return True
        if tok.startswith(("-", "+")):
            tok = tok[1:]
        weather_atoms = ["RA", "SN", "FG", "BR", "TS", "DZ", "FZ", "SH", "PL"]
        return any(atom in tok for atom in weather_atoms)

    def _fmt_wind(self, d: Optional[int], s: Optional[int], g: Optional[int]) -> str:
        if s is None:
            return "wind unavailable"
        if d is None:
            base = f"VRB@{s}kt"
        else:
            base = f"{d:03d}@{s}kt"
        if g:
            base += f" G{g}"
        return base

    def _summary_text(
        self,
        label: str,
        time_range: str,
        category: str,
        wind_text: str,
        vis_sm: Optional[float],
        ceiling_ft: Optional[int],
        weather: list[str],
    ) -> str:
        when = f"{label} {time_range}".strip()
        vis = f"{vis_sm:g}SM" if vis_sm is not None else "vis n/a"
        ceil = f"ceiling {ceiling_ft}ft" if ceiling_ft is not None else "ceiling n/a"
        wx = ", ".join(weather) if weather else "no significant weather"
        return f"{when}: {category}, wind {wind_text}, vis {vis}, {ceil}, {wx}".strip()
