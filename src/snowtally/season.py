"""ひと冬を 10 月から翌年 4 月までとして、対象の月と日別の系列を決める。

地点は札幌で、気象庁の番号は prec_no が 14、block_no が 47412 である。
月別の平年値は 1991 年から 2020 年の統計で、MONTHS と同じ並びで持つ。
"""

from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))

SAPPORO_PREC_NO = 14
SAPPORO_BLOCK_NO = "47412"
MONTHS = (10, 11, 12, 1, 2, 3, 4)
SAPPORO_MONTHLY_NORMALS_CM = (1, 30, 113, 137, 116, 74, 6)


def today_jst():
    return datetime.now(JST).date()


def season_start_year(today):
    """5 月から 9 月は、終わった直前の冬を指す"""
    return today.year if today.month >= 10 else today.year - 1


def season_months(start_year):
    return [(start_year if month >= 10 else start_year + 1, month) for month in MONTHS]


def season_range(start_year):
    return date(start_year, 10, 1), date(start_year + 1, 4, 30)


def months_to_fetch(today, backfill=False):
    """取得する年月。通常は今月と先月、backfill のときは冬の初めから今月まで"""
    this_month = (today.year, today.month)
    months = [ym for ym in season_months(season_start_year(today)) if ym <= this_month]
    if backfill:
        return months
    last_month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return [ym for ym in months if ym >= last_month]


def daily_series(start_year, snowfall_by_date):
    """10/01 から最後の観測日までの日別の降雪量。間にある欠測の日は 0 とする"""
    if not snowfall_by_date:
        return []
    first = date(start_year, 10, 1)
    days = (max(snowfall_by_date) - first).days + 1
    return [snowfall_by_date.get(first + timedelta(days=i), 0) for i in range(days)]
