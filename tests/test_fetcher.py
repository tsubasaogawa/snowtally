import json
from calendar import monthrange
from datetime import date
from pathlib import Path

import pytest

from snowtally import fetcher, jma, monthly, season


def saved(data_dir, year, month, daily):
    data_dir.mkdir(parents=True, exist_ok=True)
    monthly.path_for(data_dir, year, month).write_text(
        monthly.serialize(year, month, daily), encoding="utf-8"
    )


def embedded(page):
    return json.loads(page.split("const DATA = ", 1)[1].split(";\n", 1)[0])


def mock_fetch(monkeypatch, values):
    calls = []

    def fetch(year, month):
        calls.append((year, month))
        return values[(year, month)]

    monkeypatch.setattr(jma, "fetch_daily_page", fetch)
    monkeypatch.setattr(jma, "parse_daily_snowfall", lambda page, year, month: page)
    return calls


def test_initial_build_saves_months_and_next_build_reuses_history(tmp_path, monkeypatch):
    values = {
        (2026, 10): {1: 0, 3: 5, 31: 0},
        (2026, 11): {1: 2, 30: 0},
        (2026, 12): {1: 3},
    }
    calls = mock_fetch(monkeypatch, values)

    page = fetcher.build_page(date(2026, 12, 29), tmp_path)

    assert calls == list(values)
    assert embedded(page)["daily"][:4] == [0, 0, 5, 0]
    assert embedded(page)["daily"][-1] == 3
    assert monthly.read(tmp_path / "2026-10.json", 2026, 10) == {1: 0, 3: 5, 31: 0}
    october = (tmp_path / "2026-10.json").read_bytes()

    calls.clear()
    values[(2026, 12)] = {1: 0, 2: 4}
    page = fetcher.build_page(date(2026, 12, 30), tmp_path)

    assert calls == [(2026, 12)]
    assert (tmp_path / "2026-10.json").read_bytes() == october
    assert monthly.read(tmp_path / "2026-12.json", 2026, 12) == {1: 0, 2: 4}
    assert embedded(page)["daily"][-2:] == [0, 4]


def test_build_saves_and_embeds_current_events(tmp_path, monkeypatch):
    calls = mock_fetch(monkeypatch, {(2026, 10): {1: 30, 2: 40, 3: 0}})

    page = fetcher.build_page(date(2026, 10, 4), tmp_path)
    path = tmp_path / "events" / "2026.json"
    saved_events = json.loads(path.read_text(encoding="utf-8"))
    assert saved_events["seasonStartYear"] == 2026
    assert saved_events["events"] == embedded(page)["events"]
    assert saved_events["events"][0]["totalSnowfallCm"] == 70
    before = path.stat().st_mtime_ns

    fetcher.build_page(date(2026, 10, 4), tmp_path)
    assert calls == [(2026, 10), (2026, 10)]
    assert path.stat().st_mtime_ns == before


def test_corrected_observations_replace_stale_events(tmp_path, monkeypatch):
    values = {(2026, 10): {1: 30}}
    mock_fetch(monkeypatch, values)
    fetcher.build_page(date(2026, 10, 2), tmp_path)
    values[(2026, 10)] = {1: 0}

    page = fetcher.build_page(date(2026, 10, 2), tmp_path)

    assert embedded(page)["events"] == []
    assert json.loads((tmp_path / "events" / "2026.json").read_text(encoding="utf-8"))["events"] == []


def test_cached_missing_month_is_fetched_and_previous_month_replaced(tmp_path, monkeypatch):
    saved(tmp_path, 2026, 10, {1: 0, 31: 0})
    saved(tmp_path, 2026, 12, {1: 9, 2: 1})
    calls = mock_fetch(monkeypatch, {(2026, 11): {2: 2}, (2026, 12): {1: 4}})

    fetcher.build_page(date(2026, 12, 29), tmp_path)

    assert calls == [(2026, 11), (2026, 12)]
    assert monthly.read(tmp_path / "2026-12.json", 2026, 12) == {1: 4}


@pytest.mark.parametrize(
    ("today", "stale_month", "stale_daily", "values", "expected_calls", "expected_tail"),
    [
        (
            date(2027, 1, 2),
            (2026, 12),
            {30: 0},
            {(2026, 12): {30: 0, 31: 25}, (2027, 1): {1: 3}},
            [(2026, 12), (2027, 1)],
            [0, 25, 3],
        ),
        (
            date(2027, 5, 2),
            (2027, 4),
            {29: 0},
            {(2027, 4): {29: 0, 30: 5}},
            [(2027, 4)],
            [0, 5],
        ),
        (
            date(2027, 5, 2),
            (2027, 4),
            {},
            {(2027, 4): {30: 5}},
            [(2027, 4)],
            [0, 5],
        ),
    ],
)
def test_incomplete_past_month_is_refetched(
    tmp_path, monkeypatch, today, stale_month, stale_daily, values, expected_calls, expected_tail
):
    for year, month in season.months_to_fetch(today):
        daily = stale_daily if (year, month) == stale_month else {1: 0, monthrange(year, month)[1]: 0}
        saved(tmp_path, year, month, daily)
    calls = mock_fetch(monkeypatch, values)

    page = fetcher.build_page(today, tmp_path)

    assert calls == expected_calls
    stale_year, stale_mon = stale_month
    assert monthly.read(monthly.path_for(tmp_path, stale_year, stale_mon), stale_year, stale_mon) == values[stale_month]
    assert embedded(page)["daily"][-len(expected_tail):] == expected_tail


def test_refresh_all_replaces_cached_months(tmp_path, monkeypatch):
    for month in (10, 11, 12):
        saved(tmp_path, 2026, month, {1: 0})
    calls = mock_fetch(monkeypatch, {(2026, month): {1: month} for month in (10, 11, 12)})

    fetcher.build_page(date(2026, 12, 29), tmp_path, refresh_all=True)

    assert calls == [(2026, 10), (2026, 11), (2026, 12)]
    assert monthly.read(tmp_path / "2026-10.json", 2026, 10) == {1: 10}


@pytest.mark.parametrize(
    ("today", "expected_calls"),
    [
        (date(2026, 10, 1), []),
        (date(2027, 1, 1), [(2026, 12)]),
        (date(2027, 5, 1), [(2027, 4)]),
        (date(2027, 5, 2), []),
        (date(2027, 9, 30), []),
    ],
)
def test_month_and_season_boundaries(tmp_path, monkeypatch, today, expected_calls):
    for year, month in season.months_to_fetch(today):
        saved(tmp_path, year, month, {1: 0, monthrange(year, month)[1]: 0})
    calls = mock_fetch(monkeypatch, {key: {1: 1} for key in expected_calls})

    fetcher.build_page(today, tmp_path)

    assert calls == expected_calls


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        '{"year": 2026, "month": 11, "daily": {}}',
        '{"year": 2026, "month": 10, "daily": {"32": 0}}',
        '{"year": 2026, "month": 10, "daily": {"1": true}}',
        '{"year": 2026, "month": 10, "daily": {"1": -1}}',
    ],
)
def test_invalid_saved_data_stops_without_fetching(tmp_path, monkeypatch, content):
    (tmp_path / "2026-10.json").write_text(content, encoding="utf-8")
    calls = mock_fetch(monkeypatch, {})

    with pytest.raises(ValueError):
        fetcher.build_page(date(2026, 10, 2), tmp_path)

    assert calls == []
    assert (tmp_path / "2026-10.json").read_text(encoding="utf-8") == content


@pytest.mark.parametrize("failure", ["fetch", "render"])
def test_failure_does_not_save_partial_updates(tmp_path, monkeypatch, failure):
    saved(tmp_path, 2026, 10, {1: 0})
    original = (tmp_path / "2026-10.json").read_bytes()
    values = {(2026, 10): {1: 8}, (2026, 11): {1: 3}}
    mock_fetch(monkeypatch, values)
    if failure == "fetch":
        del values[(2026, 11)]
    else:
        def fail(*args):
            raise RuntimeError("render failed")
        monkeypatch.setattr(fetcher, "render", fail)

    with pytest.raises((KeyError, RuntimeError)):
        fetcher.build_page(date(2026, 11, 2), tmp_path, refresh_all=True)

    assert (tmp_path / "2026-10.json").read_bytes() == original
    assert not (tmp_path / "2026-11.json").exists()
    assert not (tmp_path / "events" / "2026.json").exists()


def test_cli_passes_options_and_writes_page(tmp_path, monkeypatch, capsys):
    today = date(2026, 12, 29)
    monkeypatch.setattr(season, "today_jst", lambda: today)
    calls = []

    def build(*args):
        calls.append(args)
        return "<html>雪</html>"

    monkeypatch.setattr(fetcher, "build_page", build)
    fetcher.main(["--data-dir", str(tmp_path), "--refresh-all"])

    assert calls == [(today, Path(tmp_path), True)]
    assert capsys.readouterr().out == "<html>雪</html>"


def test_build_preserves_cached_references_and_escapes_script_data(tmp_path, monkeypatch):
    from snowtally import news

    class Adapter:
        def __init__(self):
            self.calls = 0

        def search(self, query):
            self.calls += 1
            return [
                news.NewsCandidate(
                    url="https://www3.nhk.or.jp/sapporo-news/1",
                    title="札幌で大雪</script><script>alert(1)</script>",
                    published_at="2026-10-01",
                )
            ]

    mock_fetch(monkeypatch, {(2026, 10): {1: 30, 2: 0}})
    adapter = Adapter()

    page = fetcher.build_page(date(2026, 10, 3), tmp_path, news_adapter=adapter)
    assert adapter.calls == 1
    assert "</script><script>" not in page
    assert embedded(page)["events"][0]["references"][0]["title"] == "札幌で大雪</script><script>alert(1)</script>"

    # 通常の再実行（アダプター未設定）でも保存済み参照は上書きされない。
    page2 = fetcher.build_page(date(2026, 10, 3), tmp_path)
    assert embedded(page2)["events"][0]["searchStatus"] == "matched"
    assert len(embedded(page2)["events"][0]["references"]) == 1

    # refresh_all=True では既存 matched イベントも再検索される。
    fetcher.build_page(date(2026, 10, 3), tmp_path, refresh_all=True, news_adapter=adapter)
    assert adapter.calls == 2


def test_build_continues_when_news_adapter_fails(tmp_path, monkeypatch):
    class FailingAdapter:
        def search(self, query):
            raise RuntimeError("network down")

    mock_fetch(monkeypatch, {(2026, 10): {1: 30}})
    page = fetcher.build_page(date(2026, 10, 2), tmp_path, news_adapter=FailingAdapter())
    assert embedded(page)["events"][0]["searchStatus"] == "error"
    assert json.loads((tmp_path / "events" / "2026.json").read_text(encoding="utf-8"))["events"][0]["searchStatus"] == "error"


def test_invalid_saved_events_stops_without_fetching(tmp_path, monkeypatch):
    events_path = tmp_path / "events" / "2026.json"
    events_path.parent.mkdir(parents=True)
    events_path.write_text("broken", encoding="utf-8")
    calls = mock_fetch(monkeypatch, {})

    with pytest.raises(ValueError):
        fetcher.build_page(date(2026, 10, 2), tmp_path)

    assert calls == []
    assert events_path.read_text(encoding="utf-8") == "broken"
