import json
from datetime import date
from types import SimpleNamespace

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
    }


def test_handler_puts_page_with_content_type_and_cache_control(monkeypatch):
    put = {}
    monkeypatch.setenv("BUCKET_NAME", "bucket")
    monkeypatch.setattr(fetcher, "build_page", lambda today: "<html>雪</html>")
    monkeypatch.setattr(
        fetcher.boto3, "client", lambda name: SimpleNamespace(put_object=lambda **kwargs: put.update(kwargs))
    )

    fetcher.handler({}, None)

    assert put == {
        "Bucket": "bucket",
        "Key": "index.html",
        "Body": "<html>雪</html>".encode("utf-8"),
        "ContentType": "text/html; charset=utf-8",
        "CacheControl": "public, max-age=600",
    }
