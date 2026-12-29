"""気象庁の日別値からページを作り、S3 に置く Lambda。EventBridge Scheduler から起動する"""

import json
import os
import sys
from datetime import date
from pathlib import Path

import boto3

from snowtally import jma, season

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


def build_page(today):
    start_year = season.season_start_year(today)
    snowfall = {}
    for year, month in season.months_to_fetch(today):
        page = jma.fetch_daily_page(season.SAPPORO_PREC_NO, season.SAPPORO_BLOCK_NO, year, month)
        for day, cm in jma.parse_daily_snowfall(page, year, month).items():
            snowfall[date(year, month, day)] = cm
    return render(start_year, season.daily_series(start_year, snowfall))


def handler(event, context):
    body = build_page(season.today_jst()).encode("utf-8")
    boto3.client("s3").put_object(
        Bucket=os.environ["BUCKET_NAME"],
        Key="index.html",
        Body=body,
        ContentType="text/html; charset=utf-8",
        CacheControl=f"public, max-age={CACHE_SECONDS}",
    )


if __name__ == "__main__":
    sys.stdout.write(build_page(season.today_jst()))
