"""保存済みの日別値を更新し、ページを作る。"""

import argparse
import json
import re
import sys
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

from snowtally import events, jma, monthly, news, season

SOURCE_DIR = Path(__file__).parent
PAGE = (SOURCE_DIR / "page.html").read_text(encoding="utf-8")
ASSETS = {
    "__CSS__": (SOURCE_DIR / "page.css").read_text(encoding="utf-8"),
    "__JS__": (SOURCE_DIR / "page.js").read_text(encoding="utf-8"),
    "__SNOW_JS__": (SOURCE_DIR / "snow.js").read_text(encoding="utf-8"),
}


def _embed_json(data):
    """script 要素内で </script> 等が解釈されないよう危険な文字をエスケープする。"""
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render(start_year, daily, found_events=None):
    if found_events is None:
        found_events = events.detect(start_year, daily)
    data = {
        "startYear": start_year,
        "months": season.MONTHS,
        "normals": season.SAPPORO_MONTHLY_NORMALS_CM,
        "daily": daily,
        "events": found_events,
    }
    replacements = {**ASSETS, "__DATA__": _embed_json(data)}
    return re.sub(
        r"__CSS__|__JS__|__SNOW_JS__|__DATA__",
        lambda match: replacements[match.group()],
        PAGE,
    )


def build_page(today, data_dir=Path("data"), refresh_all=False, news_adapter=None):
    data_dir = Path(data_dir)
    start_year = season.season_start_year(today)
    events_path = events.path_for(data_dir, start_year)
    cached_events = events.read(events_path, start_year) if events_path.exists() else []
    snowfall = {}
    updates = {}
    yesterday = today - timedelta(days=1)
    for year, month in season.months_to_fetch(today):
        path = monthly.path_for(data_dir, year, month)
        daily = monthly.read(path, year, month) if path.exists() else None
        if (
            refresh_all
            or daily is None
            or (year, month) == (yesterday.year, yesterday.month)
            or max(daily, default=0) < monthrange(year, month)[1]
        ):
            page = jma.fetch_daily_page(year, month)
            daily = jma.parse_daily_snowfall(page, year, month)
            updates[path] = monthly.serialize(year, month, daily)
        for day, cm in daily.items():
            snowfall[date(year, month, day)] = cm

    daily = season.daily_series(start_year, snowfall)
    detected = events.detect(start_year, daily)
    merged = events.merge_cache(detected, cached_events)
    adapter = news.default_adapter() if news_adapter is None else news_adapter
    found_events = news.enrich_events(merged, adapter, refresh_all=refresh_all)
    page = render(start_year, daily, found_events)
    updates[events_path] = events.serialize(start_year, found_events)
    for path, content in updates.items():
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="月別 JSON の保存先")
    parser.add_argument("--refresh-all", action="store_true", help="対象の全月を再取得する")
    args = parser.parse_args(argv)
    sys.stdout.write(build_page(season.today_jst(), args.data_dir, args.refresh_all))


if __name__ == "__main__":
    main()
