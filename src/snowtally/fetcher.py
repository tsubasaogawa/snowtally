"""気象庁の日別値を取得して DynamoDB に書く Lambda。EventBridge Scheduler から起動する"""

from datetime import date

from snowtally import jma, season, store


def handler(event, context):
    """event に {"backfill": true} を渡すと、冬の初めから今月までを取り直す"""
    written = 0
    for year, month in season.months_to_fetch(season.today_jst(), bool(event.get("backfill"))):
        page = jma.fetch_daily_page(season.SAPPORO_PREC_NO, season.SAPPORO_BLOCK_NO, year, month)
        by_day = jma.parse_daily_snowfall(page, year, month)
        store.put_snowfall(
            season.SAPPORO_BLOCK_NO, {date(year, month, day): cm for day, cm in by_day.items()}
        )
        written += len(by_day)
    return {"written": written}
