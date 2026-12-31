import json
from datetime import date
from pathlib import Path

from snowtally import events, jma, season


def series(start_year, values):
    first = date(start_year, 10, 1)
    last = max(values)
    return [values.get(first.fromordinal(first.toordinal() + i), 0)
            for i in range((last - first).days + 1)]


def test_detection_merges_consecutive_days_across_month_and_year():
    daily = series(2026, {
        date(2026, 12, 14): 15,
        date(2026, 12, 30): 11,
        date(2026, 12, 31): 17,
        date(2027, 1, 1): 27,
    })
    found = events.detect(2026, daily)
    assert found == [
        {
            "id": "2026-12-14",
            "startDate": "2026-12-14",
            "endDate": "2026-12-14",
            "totalSnowfallCm": 15,
            "peakDailySnowfallCm": 15,
            "searchStatus": "not_searched",
        },
        {
            "id": "2026-12-31",
            "startDate": "2026-12-31",
            "endDate": "2027-01-01",
            "totalSnowfallCm": 44,
            "peakDailySnowfallCm": 27,
            "searchStatus": "not_searched",
        },
    ]
    assert events.detect(2026, daily) == found
    assert json.loads(events.serialize(2026, found)) == {
        "version": 1, "seasonStartYear": 2026, "events": found,
    }


def test_both_thresholds_and_leap_month_length(monkeypatch):
    normals = list(season.SAPPORO_MONTHLY_NORMALS_CM)
    normals[4] = 145
    monkeypatch.setattr(season, "SAPPORO_MONTHLY_NORMALS_CM", tuple(normals))
    daily = series(2027, {date(2028, 2, 28): 14, date(2028, 2, 29): 15})
    found = events.detect(2027, daily)
    assert [event["startDate"] for event in found] == ["2028-02-29"]

    daily = series(2026, {date(2027, 2, 28): 15})
    assert events.detect(2026, daily) == []


def test_missing_or_non_candidate_day_separates_events():
    daily = series(2026, {date(2026, 10, 1): 15, date(2026, 10, 3): 16})
    assert [event["startDate"] for event in events.detect(2026, daily)] == [
        "2026-10-01", "2026-10-03",
    ]
    assert events.detect(2026, []) == []


def test_december_fixture_detects_expected_snowfall():
    fixture = Path(__file__).parent / "fixtures" / "daily_2026_12.html"
    values = jma.parse_daily_snowfall(fixture.read_text(encoding="utf-8"), 2026, 12)
    daily = season.daily_series(2026, {date(2026, 12, day): cm for day, cm in values.items()})

    found = events.detect(2026, daily)

    assert [(item["startDate"], item["endDate"], item["totalSnowfallCm"]) for item in found] == [
        ("2026-12-14", "2026-12-14", 15),
        ("2026-12-25", "2026-12-26", 44),
    ]
