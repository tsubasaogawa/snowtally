"""日別降雪量から注釈を付ける期間を検出し、保存用 JSON とキャッシュを扱う。"""

import json
import re
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

from snowtally import news, season

MIN_DAILY_SNOWFALL_CM = 20
NORMAL_DAILY_MULTIPLIER = 3
VALID_SEARCH_STATUSES = ("not_searched", "matched", "not_found", "error")
_REQUIRED_EVENT_KEYS = frozenset(
    {"id", "startDate", "endDate", "totalSnowfallCm", "peakDailySnowfallCm", "searchStatus"}
)
_OPTIONAL_EVENT_KEYS = frozenset({"references"})


def path_for(data_dir, start_year):
    return Path(data_dir) / "events" / f"{start_year:04d}.json"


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


def read(path, start_year):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError(f"{path}: JSON を読み取れない") from exc

    if (
        not isinstance(data, dict)
        or set(data) != {"version", "seasonStartYear", "events"}
        or type(data["version"]) is not int
        or data["version"] != 1
        or type(data["seasonStartYear"]) is not int
        or data["seasonStartYear"] != start_year
        or not isinstance(data["events"], list)
    ):
        raise ValueError(f"{path}: 注釈データの形式が正しくない")

    validated = []
    seen_ids = set()
    for item in data["events"]:
        _validate_event(path, item)
        if item["id"] in seen_ids:
            raise ValueError(f"{path}: イベント id が重複している: {item['id']!r}")
        seen_ids.add(item["id"])
        validated.append(item)
    return validated


def merge_cache(detected, cached):
    """期間と観測値が一致するイベントだけ既存の検索結果を引き継ぐ。"""
    by_id = {event["id"]: event for event in cached}
    merged = []
    for event in detected:
        previous = by_id.get(event["id"])
        if previous is not None and _observation_key(previous) == _observation_key(event):
            merged.append(dict(previous))
        else:
            merged.append(dict(event))
    return merged


def _observation_key(event):
    return (
        event["startDate"],
        event["endDate"],
        event["totalSnowfallCm"],
        event["peakDailySnowfallCm"],
    )


def _validate_event(path, item):
    if not isinstance(item, dict):
        raise ValueError(f"{path}: イベント項目がオブジェクトでない")
    keys = set(item)
    if not _REQUIRED_EVENT_KEYS <= keys or not keys <= (_REQUIRED_EVENT_KEYS | _OPTIONAL_EVENT_KEYS):
        raise ValueError(f"{path}: イベントの項目が正しくない")
    for key in ("id", "startDate", "endDate"):
        if not isinstance(item[key], str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", item[key]):
            raise ValueError(f"{path}: イベントの日付が正しくない")
        try:
            date.fromisoformat(item[key])
        except ValueError as exc:
            raise ValueError(f"{path}: イベントの日付が正しくない") from exc
    if item["startDate"] > item["endDate"]:
        raise ValueError(f"{path}: イベントの開始日が終了日より後である")
    total = item["totalSnowfallCm"]
    peak = item["peakDailySnowfallCm"]
    if type(total) is not int or type(peak) is not int or total < 0 or peak < 0 or peak > total:
        raise ValueError(f"{path}: イベントの降雪量が正しくない")
    status = item["searchStatus"]
    if status not in VALID_SEARCH_STATUSES:
        raise ValueError(f"{path}: searchStatus が正しくない")
    references = item.get("references")
    if references is not None:
        if not isinstance(references, list) or len(references) > news.MAX_REFERENCES:
            raise ValueError(f"{path}: references の件数が正しくない")
        for ref in references:
            try:
                news.validate_reference(ref)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
    if status == "matched" and not references:
        raise ValueError(f"{path}: matched なイベントに references がない")
    if status != "matched" and references:
        raise ValueError(f"{path}: {status} なイベントに references を持てない")


def serialize(start_year, found):
    return json.dumps(
        {"version": 1, "seasonStartYear": start_year, "events": found},
        ensure_ascii=False,
        indent=2,
    ) + "\n"
