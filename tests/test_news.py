import logging
import json
from urllib.request import Request

import pytest

from snowtally import news


def sample_event(**overrides):
    event = {
        "id": "2026-12-25",
        "startDate": "2026-12-25",
        "endDate": "2026-12-26",
        "totalSnowfallCm": 44,
        "peakDailySnowfallCm": 27,
        "searchStatus": "not_searched",
    }
    event.update(overrides)
    return event


class FakeAdapter:
    def __init__(self, candidates=None, error=None):
        self.candidates = candidates or []
        self.error = error
        self.queries = []

    def search(self, query):
        self.queries.append(query)
        if self.error is not None:
            raise self.error
        return self.candidates


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_default_adapter_reads_api_key_only_from_environment(monkeypatch):
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    assert news.default_adapter() is None

    monkeypatch.setenv("EXA_API_KEY", "test-secret")
    assert isinstance(news.default_adapter(), news.ExaSearchAdapter)

    assert news.default_adapter("   ") is None


def test_exa_adapter_builds_authenticated_request_and_maps_results(monkeypatch):
    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return FakeResponse(
            {
                "results": [
                    {
                        "url": "https://www.jma.go.jp/bosai/info/1",
                        "title": "札幌で大雪",
                        "publishedDate": "2026-12-25T15:30:00.000Z",
                        "highlights": ["札幌を中心に大雪", "交通への影響"],
                    },
                    {
                        "url": "https://example.com/no-date",
                        "title": "日付なし",
                    },
                ]
            }
        )

    monkeypatch.setattr(news.urllib.request, "urlopen", fake_urlopen)
    candidates = news.ExaSearchAdapter("test-secret").search(news.build_query(sample_event()))

    assert candidates == [
        news.NewsCandidate(
            url="https://www.jma.go.jp/bosai/info/1",
            title="札幌で大雪",
            published_at="2026-12-25",
            metadata="札幌を中心に大雪 交通への影響",
        )
    ]
    request, timeout = requests[0]
    assert isinstance(request, Request)
    assert request.get_header("Authorization") == "Bearer test-secret"
    assert request.get_header("Content-type") == "application/json"
    assert timeout == news.EXA_TIMEOUT_SECONDS
    body = json.loads(request.data)
    assert body["type"] == "auto"
    assert body["numResults"] == news.EXA_NUM_RESULTS
    assert body["startPublishedDate"] == "2026-12-24T00:00:00+09:00"
    assert body["endPublishedDate"] == "2026-12-27T23:59:59+09:00"
    assert body["includeDomains"] == [
        domain for rule in news.SOURCE_RULES for domain in rule.domains
    ]
    assert body["contents"] == {"highlights": True}
    assert "test-secret" not in request.data.decode("utf-8")


def test_exa_adapter_rejects_invalid_response(monkeypatch):
    monkeypatch.setattr(
        news.urllib.request,
        "urlopen",
        lambda request, timeout: FakeResponse({"unexpected": []}),
    )

    with pytest.raises(ValueError, match="results"):
        news.ExaSearchAdapter("test-secret").search(news.build_query(sample_event()))


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.jma.go.jp/bosai/information/", True),
        ("http://www3.nhk.or.jp/sapporo-news/20261226/test.html", True),
        ("javascript:alert(1)", False),
        ("data:text/html,<script>alert(1)</script>", False),
        ("https://user:pass@www.jma.go.jp/", False),
        ("https://www.jma.go.jp/a b", False),
        ("", False),
        ("not-a-url", False),
    ],
)
def test_is_safe_url(url, expected):
    assert news.is_safe_url(url) is expected


def test_match_source_enforces_domain_boundaries():
    assert news.match_source("https://www.jma.go.jp/bosai/").publisher == "気象庁"
    assert news.match_source("https://news.web.nhk/newsweb/na/na-k1").publisher == "NHK"
    assert news.match_source("https://www.stv.jp/news/item").priority == 4
    assert news.match_source("https://news.yahoo.co.jp/articles/123") is None
    assert news.match_source("https://fake-nhk.or.jp/article") is None
    assert news.match_source("https://nhk.or.jp.evil.example/article") is None


def test_filter_and_select_prioritizes_primary_and_article_without_summary():
    candidates = [
        # 許可外ドメイン（ポータル）は除外する。
        news.NewsCandidate(
            url="https://news.yahoo.co.jp/articles/999",
            title="札幌で大雪",
            published_at="2026-12-26",
        ),
        # 期間外（±2日超）は除外する。
        news.NewsCandidate(
            url="https://www3.nhk.or.jp/sapporo-news/old",
            title="札幌で大雪",
            published_at="2026-12-22",
        ),
        # 札幌または気象語が欠ける記事は除外する。
        news.NewsCandidate(
            url="https://www3.nhk.or.jp/sapporo-news/no-weather",
            title="札幌の年末イベント",
            published_at="2026-12-26",
        ),
        news.NewsCandidate(
            url="https://www.stv.jp/news/snow",
            title="札幌で積雪急増",
            published_at="2026-12-26",
        ),
        news.NewsCandidate(
            url="https://www3.nhk.or.jp/sapporo-news/snow",
            title="札幌で大雪 交通に影響",
            published_at="2026-12-26",
            metadata="本文には保存しない要約メタデータ",
        ),
        news.NewsCandidate(
            url="https://www.jma.go.jp/bosai/info/20261225",
            title="大雪に関する石狩地方気象情報",
            published_at="2026-12-25",
            metadata="札幌市を中心に大雪",
        ),
    ]

    selected = news.filter_and_select(sample_event(), candidates, "2026-12-26T12:10:00+09:00")

    assert [item["publisher"] for item in selected] == ["気象庁", "NHK"]
    assert [item["kind"] for item in selected] == ["primary", "article"]
    assert [item["priority"] for item in selected] == [1, 2]
    assert all("summary" not in item and "metadata" not in item for item in selected)
    for item in selected:
        news.validate_reference(item)


def test_filter_and_select_allows_two_distinct_publishers_without_primary():
    candidates = [
        news.NewsCandidate(
            url="https://www3.nhk.or.jp/sapporo-news/1",
            title="札幌で大雪",
            published_at="2026-12-25",
        ),
        news.NewsCandidate(
            url="https://www3.nhk.or.jp/sapporo-news/2",
            title="札幌の積雪さらに増加",
            published_at="2026-12-26",
        ),
        news.NewsCandidate(
            url="https://www.hokkaido-np.co.jp/article/1",
            title="札幌で記録的な降雪",
            published_at="2026-12-26",
        ),
    ]

    selected = news.filter_and_select(sample_event(), candidates, "2026-12-26T12:10:00+09:00")

    assert [item["publisher"] for item in selected] == ["NHK", "北海道新聞"]


def test_enrich_events_policy_and_error_handling(caplog):
    adapter = FakeAdapter(
        candidates=[
            news.NewsCandidate(
                url="https://www3.nhk.or.jp/sapporo-news/1",
                title="札幌で大雪",
                published_at="2026-12-25",
            )
        ]
    )
    matched = news.annotate_event(sample_event(), adapter, searched_at="2026-12-26T12:10:00+09:00")
    assert matched["searchStatus"] == "matched"
    assert len(matched["references"]) == 1

    not_found = sample_event(id="2026-12-14", startDate="2026-12-14", endDate="2026-12-14", searchStatus="not_found")
    errored = sample_event(id="2026-12-20", startDate="2026-12-20", endDate="2026-12-20", searchStatus="error")

    # 通常時は not_searched / error のみ検索し、matched / not_found は保持する。
    adapter.queries.clear()
    updated = news.enrich_events([matched, not_found, errored], adapter, refresh_all=False, searched_at="2026-12-27T12:10:00+09:00")
    assert [q.event_id for q in adapter.queries] == ["2026-12-20"]
    assert updated[0] == matched
    assert updated[1] == not_found
    assert updated[2]["searchStatus"] == "not_found"

    # refresh_all 時に一時的なエラーが出ても、既存の matched 参照は保持する。
    failing = FakeAdapter(error=RuntimeError("boom"))
    with caplog.at_level(logging.WARNING):
        refreshed = news.enrich_events([matched, not_found], failing, refresh_all=True, searched_at="2026-12-28T12:10:00+09:00")
    assert [q.event_id for q in failing.queries] == ["2026-12-25", "2026-12-14"]
    assert refreshed[0] == matched
    assert refreshed[1]["searchStatus"] == "error"
    assert "ニュース検索に失敗した" in caplog.text


def test_build_query_uses_one_day_margin():
    query = news.build_query(sample_event())
    assert query.location == "札幌"
    assert query.start_date == "2026-12-24"
    assert query.end_date == "2026-12-27"
    assert query.keywords == news.SEARCH_KEYWORDS
