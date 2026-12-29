from pathlib import Path

import pytest

from snowtally import jma

FIXTURES = Path(__file__).parent / "fixtures"


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_december_page_is_read_up_to_last_observed_day():
    snowfall = jma.parse_daily_snowfall(read("daily_2026_12.html"), 2026, 12)

    assert sorted(snowfall) == list(range(1, 29))
    assert snowfall[26] == 27
    assert snowfall[27] == 0
    assert sum(snowfall.values()) == 135


def test_october_page_without_snow_is_all_zero():
    snowfall = jma.parse_daily_snowfall(read("daily_2026_10.html"), 2026, 10)

    assert snowfall == {day: 0 for day in range(1, 32)}


def test_row_count_must_match_days_in_month():
    with pytest.raises(jma.PageFormatError):
        jma.parse_daily_snowfall(read("daily_2026_12.html"), 2026, 11)


def test_page_without_snowfall_header_is_rejected():
    page = read("daily_2026_12.html").replace("降雪", "")

    with pytest.raises(jma.PageFormatError):
        jma.parse_daily_snowfall(page, 2026, 12)


def test_row_with_unexpected_cell_count_is_rejected():
    page = read("daily_2026_12.html").replace("<td class=\"data_0_0\">1008.1</td>", "")

    with pytest.raises(jma.PageFormatError):
        jma.parse_daily_snowfall(page, 2026, 12)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("--", 0), ("-- ]", 0), ("0", 0), ("27", 27), ("12)", 12), ("3 ]", 3), ("", None), ("×", None), ("///", None)],
)
def test_parse_value(text, expected):
    assert jma._parse_value(text) == expected


@pytest.mark.parametrize("text", ["abc", "1.5", "-3"])
def test_parse_value_rejects_unknown_text(text):
    with pytest.raises(jma.PageFormatError):
        jma._parse_value(text)
