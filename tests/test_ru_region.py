import pytest

from knoxbuild.regional import detect_region, profile

CYR = {"features": [{"properties": {"name": f"Улица {i}"}} for i in range(40)]}
HAN = {"features": [{"properties": {"name": f"中路{i}"}} for i in range(40)]}
EMPTY = {"features": []}


def _bbox(lon, lat):
    return {"west": lon - .01, "east": lon + .01, "south": lat - .01, "north": lat + .01}


@pytest.mark.parametrize("c", ["RU", "BY", "KZ"])
def test_russia_belarus_kazakhstan_are_ru(c):
    assert detect_region(EMPTY, None, c) == "ru"
    assert detect_region(CYR, None, c) == "ru"


@pytest.mark.parametrize("c", ["UA", "BG", "RS", None])
def test_other_cyrillic_countries_are_not(c):
    assert detect_region(CYR, None, c) is None


def test_no_country_and_no_names_is_default_even_in_russia():
    assert detect_region(EMPTY, _bbox(58.98, 53.41), None) is None


def test_russian_country_beats_the_chinese_box():
    assert detect_region(EMPTY, _bbox(83.7, 53.3), "RU") == "ru"


def test_chinese_names_still_win():
    assert detect_region(HAN, None, "RU") == "cn"


def test_profile_ru():
    assert profile("ru").code == "ru"
