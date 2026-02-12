from backend.services.briefing import BriefingService


class DummyProvider:
    async def fetch_latest_metar(self, icao: str):
        return None

    async def fetch_latest_taf(self, icao: str):
        return None

    async def fetch_notams(self, icao: str):
        return []

    async def fetch_airport_info(self, icao: str):
        return None


def test_risk_red_when_lifr_and_ts():
    svc = BriefingService(DummyProvider())
    metar = {
        "flight_category": "LIFR",
        "wind": {"speed_kt": 22, "gust_kt": 35},
        "weather": ["TSRA"],
        "temperature_c": 1,
    }
    taf = [{"flight_category": "IFR"}]
    risk = svc._compute_risk(metar, taf, ["Runway closure or work in progress indicated."])
    assert risk["level"] == "RED"
    assert risk["score"] >= 60


def test_notam_impact_parsing():
    svc = BriefingService(DummyProvider())
    notams = [
        {"text": "RWY 10/28 CLSD"},
        {"text": "ILS RWY 28 U/S"},
    ]
    impacts = svc._extract_notam_impacts(notams)
    assert any("Runway closure" in i for i in impacts)
    assert any("Navigation aid outage" in i for i in impacts)
