"""保存済みの日別値を更新し、ページを作る。"""

import argparse
import json
import sys
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

from snowtally import events, jma, monthly, season

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")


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
    return PAGE.replace("__DATA__", json.dumps(data))


def build_page(today, data_dir=Path("data"), refresh_all=False):
    data_dir = Path(data_dir)
    start_year = season.season_start_year(today)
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
    found_events = events.detect(start_year, daily)
    page = render(start_year, daily, found_events)
    updates[data_dir / "events" / f"{start_year}.json"] = events.serialize(start_year, found_events)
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
