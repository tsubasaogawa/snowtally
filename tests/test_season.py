import json
from datetime import date
from pathlib import Path

import pytest

from snowtally import fetcher, season


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 10, 1), 2026),
        (date(2026, 12, 29), 2026),
        (date(2027, 4, 30), 2026),
        (date(2027, 9, 30), 2026),
        (date(2027, 10, 1), 2027),
    ],
)
def test_season_start_year(today, expected):
    assert season.season_start_year(today) == expected


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 10, 1), []),
        (date(2026, 10, 2), [(2026, 10)]),
        (date(2026, 12, 29), [(2026, 10), (2026, 11), (2026, 12)]),
        (date(2027, 1, 1), [(2026, 10), (2026, 11), (2026, 12)]),
        (date(2027, 1, 2), [(2026, 10), (2026, 11), (2026, 12), (2027, 1)]),
        (date(2027, 6, 15), season.season_months(2026)),
    ],
)
def test_months_to_fetch(today, expected):
    assert season.months_to_fetch(today) == expected


def test_daily_series_fills_gaps_with_zero():
    snowfall = {date(2026, 10, 1): 0, date(2026, 10, 3): 5}

    assert season.daily_series(2026, snowfall) == [0, 0, 5]


def test_daily_series_is_empty_without_observations():
    assert season.daily_series(2026, {}) == []


def test_render_embeds_data_as_json():
    page = fetcher.render(2026, [0, 0, 5])

    assert "__DATA__" not in page
    embedded = page.split("const DATA = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(embedded) == {
        "startYear": 2026,
        "months": [10, 11, 12, 1, 2, 3, 4],
        "normals": [1, 30, 113, 137, 116, 74, 6],
        "daily": [0, 0, 5],
        "events": [],
    }


def test_render_inlines_assets_without_replacing_placeholders_in_data():
    title = "__CSS__ __JS__ __SNOW_JS__ __DATA__ </script>"
    page = fetcher.render(2026, [], [{"title": title}])
    embedded = page.split("const DATA = ", 1)[1].split(";\n", 1)[0]
    source_dir = Path(fetcher.__file__).parent

    assert json.loads(embedded)["events"][0]["title"] == title
    assert "</script>" not in embedded
    assert f"<style>\n{(source_dir / 'page.css').read_text(encoding='utf-8')}</style>" in page
    assert f"\n{(source_dir / 'page.js').read_text(encoding='utf-8')}</script>" in page
    assert f'<script type="module">\n{(source_dir / "snow.js").read_text(encoding="utf-8")}</script>' in page


def test_render_keeps_monthly_table_collapsed_by_default():
    page = fetcher.render(2026, [0, 0, 5])

    assert page.count("<details class=\"monthly\">") == 1
    monthly = page.split('<details class="monthly">', 1)[1].split("</details>", 1)[0]
    assert '<summary><h2 class="dads-heading" data-size="24">月別の値</h2></summary>' in monthly
    assert '<table class="dads-table" id="tbl"></table>' in monthly


def test_render_supports_system_dark_mode():
    page = fetcher.render(2026, [0, 0, 5])

    assert '<meta name="color-scheme" content="light dark">' in page
    assert "color-scheme: light dark;" in page
    assert "@media (prefers-color-scheme: dark)" in page
    assert "--white: #121212;" in page
