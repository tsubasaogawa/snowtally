"""気象庁「過去の気象データ検索」の日別値のページから、日ごとの降雪量を読む"""

import html
import re
import urllib.request
from calendar import monthrange

DAILY_URL = (
    "https://www.data.jma.go.jp/stats/etrn/view/daily_s1.php"
    "?prec_no={prec_no}&block_no={block_no}&year={year}&month={month}&day=&view=p4"
)
CELLS_PER_ROW = 21
SNOWFALL_TOTAL_INDEX = 17
TIMEOUT_SECONDS = 20


class PageFormatError(Exception):
    """ページの作りが想定と違うときに投げる"""


def fetch_daily_page(prec_no, block_no, year, month):
    url = DAILY_URL.format(prec_no=prec_no, block_no=block_no, year=year, month=month)
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
        return response.read().decode("utf-8")


def parse_daily_snowfall(page, year, month):
    """日から降雪量 cm への dict を返す。観測値がまだ無い日と欠測の日は含めない"""
    if "降雪" not in page:
        raise PageFormatError("降雪の列が見つからない")

    snowfall = {}
    days_seen = 0
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [
            html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        if not cells or not cells[0].isdigit():
            continue
        if len(cells) != CELLS_PER_ROW:
            raise PageFormatError(f"{cells[0]} 日の行が {len(cells)} 列ある")
        days_seen += 1
        value = _parse_value(cells[SNOWFALL_TOTAL_INDEX])
        if value is not None:
            snowfall[int(cells[0])] = value

    days_in_month = monthrange(year, month)[1]
    if days_seen != days_in_month:
        raise PageFormatError(f"日の行が {days_seen} 行ある。{year}/{month:02d} は {days_in_month} 日ある")
    return snowfall


def _parse_value(text):
    """気象庁の記号を読む。

    空欄は未観測、「--」は現象なし、「×」「///」「#」は欠測か疑問値である。
    末尾の「)」「]」は準正常値と資料不足値の印で、値はそのまま使う。
    """
    if text in ("", "×", "///", "#"):
        return None
    matched = re.fullmatch(r"(--|\d+)\s*[)\]]?", text)
    if not matched:
        raise PageFormatError(f"降雪量として読めない値: {text!r}")
    return 0 if matched.group(1) == "--" else int(matched.group(1))
