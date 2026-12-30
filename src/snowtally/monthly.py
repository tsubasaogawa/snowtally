"""月ごとの日別降雪量を JSON に保存する。"""

import json
from calendar import monthrange


def path_for(data_dir, year, month):
    return data_dir / f"{year:04d}-{month:02d}.json"


def read(path, year, month):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError(f"{path}: JSON を読み取れない") from exc

    if (
        not isinstance(data, dict)
        or set(data) != {"year", "month", "daily"}
        or type(data["year"]) is not int
        or data["year"] != year
        or type(data["month"]) is not int
        or data["month"] != month
        or not isinstance(data["daily"], dict)
    ):
        raise ValueError(f"{path}: 月別データの形式が正しくない")

    daily = {}
    for day, cm in data["daily"].items():
        if (
            not day.isascii()
            or not day.isdigit()
            or str(int(day)) != day
            or not 1 <= int(day) <= monthrange(year, month)[1]
            or type(cm) is not int
            or cm < 0
        ):
            raise ValueError(f"{path}: 日別データが正しくない")
        daily[int(day)] = cm
    return daily


def serialize(year, month, daily):
    data = {
        "year": year,
        "month": month,
        "daily": {str(day): daily[day] for day in sorted(daily)},
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
