from backend.parsers.metar import MetarParser


parser = MetarParser()


def test_parse_basic_vfr():
    raw = "KBOI 101753Z 21008KT 10SM FEW080 18/07 A3005 RMK AO2"
    d = parser.parse(raw)
    assert d["observation_time_z"] == "101753Z"
    assert d["wind"]["direction"] == 210
    assert d["visibility_sm"] == 10
    assert d["flight_category"] == "VFR"


def test_parse_ifr_ceiling():
    raw = "KSLC 101754Z 16012G22KT 2SM -RA BR OVC006 05/03 A2988 RMK AO2"
    d = parser.parse(raw)
    assert d["ceiling_ft"] == 600
    assert d["flight_category"] == "IFR"
    assert "-RA" in d["weather"]


def test_parse_lifr_visibility():
    raw = "KSEA 101753Z 00000KT 1/2SM FG VV002 02/02 A2990 RMK AO2"
    d = parser.parse(raw)
    assert d["wind"]["is_calm"] is True
    assert d["visibility_sm"] == 0.5
    assert d["flight_category"] == "LIFR"


def test_parse_variable_wind():
    raw = "KDEN 101753Z VRB06KT 320V020 5SM HZ SCT020 BKN050 12/M01 A3010 RMK AO2"
    d = parser.parse(raw)
    assert d["wind"]["is_variable"] is True
    assert d["wind"]["variable_from"] == 320
    assert d["wind"]["variable_to"] == 20


def test_parse_qnh_and_remarks():
    raw = "EGLL 101750Z 25015KT 9999 -DZ BKN012 08/06 Q1013 RMK AO1 SLP132"
    d = parser.parse(raw)
    assert d["qnh_hpa"] == 1013
    assert d["remarks_decoded"]
