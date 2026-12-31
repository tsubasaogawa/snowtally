"""日別降雪量から注釈を付ける期間を検出する。"""

import json
from calendar import monthrange
from datetime import date, timedelta

from snowtally import season

MIN_DAILY_SNOWFALL_CM = 15
NORMAL_DAILY_MULTIPLIER = 3


def detect(start_year, daily):
    normals = dict(zip(season.MONTHS, season.SAPPORO_MONTHLY_NORMALS_CM))
    first = date(start_year, 10, 1)
    found = []
    for index, cm in enumerate(daily):
        day = first + timedelta(days=index)
        normal = normals[day.month]
        if cm < MIN_DAILY_SNOWFALL_CM or cm * monthrange(day.year, day.month)[1] < normal * NORMAL_DAILY_MULTIPLIER:
            continue
        day_string = day.isoformat()
        if found and date.fromisoformat(found[-1]["endDate"]) + timedelta(days=1) == day:
            event = found[-1]
            event["endDate"] = day_string
            event["totalSnowfallCm"] += cm
            event["peakDailySnowfallCm"] = max(event["peakDailySnowfallCm"], cm)
        else:
            found.append({
                "id": day_string,
                "startDate": day_string,
                "endDate": day_string,
                "totalSnowfallCm": cm,
                "peakDailySnowfallCm": cm,
                "searchStatus": "not_searched",
            })
    return found


def serialize(start_year, found):
    return json.dumps(
        {"version": 1, "seasonStartYear": start_year, "events": found},
        ensure_ascii=False,
        indent=2,
    ) + "\n"
