"""DynamoDB の値を埋め込んだページを返す Lambda。CloudFront の後ろの関数 URL で動く"""

import json
from pathlib import Path

from snowtally import season, store

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")
CACHE_SECONDS = 600


def render(start_year, daily):
    data = {
        "startYear": start_year,
        "months": season.MONTHS,
        "normals": season.SAPPORO_MONTHLY_NORMALS_CM,
        "daily": daily,
    }
    return PAGE.replace("__DATA__", json.dumps(data))


def handler(event, context):
    if event.get("rawPath", "/") != "/":
        return {
            "statusCode": 404,
            "headers": {"content-type": "text/plain; charset=utf-8"},
            "body": "Not Found",
        }
    start_year = season.season_start_year(season.today_jst())
    first, last = season.season_range(start_year)
    daily = season.daily_series(
        start_year, store.query_snowfall(season.SAPPORO_BLOCK_NO, first, last)
    )
    return {
        "statusCode": 200,
        "headers": {
            "content-type": "text/html; charset=utf-8",
            "cache-control": f"public, max-age={CACHE_SECONDS}",
        },
        "body": render(start_year, daily),
    }
