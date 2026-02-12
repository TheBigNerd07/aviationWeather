from backend.parsers.category import compute_flight_category


def test_category_vfr():
    assert compute_flight_category(3500, 10) == "VFR"


def test_category_mvfr_by_visibility():
    assert compute_flight_category(8000, 4) == "MVFR"


def test_category_ifr_by_ceiling():
    assert compute_flight_category(700, 10) == "IFR"


def test_category_lifr_by_visibility():
    assert compute_flight_category(1500, 0.5) == "LIFR"


def test_worst_of_visibility_and_ceiling():
    assert compute_flight_category(4000, 2) == "IFR"
