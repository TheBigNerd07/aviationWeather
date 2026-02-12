from backend.parsers.taf import TafParser


parser = TafParser()


def test_parse_taf_with_tempo():
    raw = (
        "TAF KBOI 101720Z 1018/1118 22012KT P6SM SCT030 BKN060 "
        "TEMPO 1020/1024 4SM -RA BKN020 "
        "FM110200 25010KT P6SM SCT040"
    )
    d = parser.parse(raw)
    assert len(d["timeline"]) >= 3
    assert d["timeline"][1]["label"] == "TEMPO"


def test_parse_taf_with_prob():
    raw = (
        "TAF KSLC 101730Z 1018/1124 17010KT P6SM FEW050 "
        "PROB30 1102/1106 2SM TSRA BKN020CB"
    )
    d = parser.parse(raw)
    labels = [b["label"] for b in d["timeline"]]
    assert "PROB30" in labels


def test_parse_taf_ifr_block_category():
    raw = (
        "TAF KSEA 101720Z 1018/1124 20008KT P6SM BKN030 "
        "FM110600 18010KT 2SM RA OVC007"
    )
    d = parser.parse(raw)
    fm_block = [b for b in d["timeline"] if b["label"] == "FM"][0]
    assert fm_block["flight_category"] == "IFR"
